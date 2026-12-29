"""Bộ test chung cho mọi driver. File test của từng driver kế thừa DriverContract và khai năm fixture:

driver  driver thật
spec    InstanceSpec riêng cho test, tự dọn sau khi xong
probe   nhìn vào bản chạy: sql(câu lệnh) chạy trên CSDL; backup_sh(lệnh) chạy trong container sao lưu; health(); url
newer   phiên bản "next": chạy tốt và mới hơn "test", image đã có sẵn
engineless  số phiên bản chưa có bộ máy (0.3.0 trở về trước), image đã có sẵn
"""
import time
from dataclasses import replace
from datetime import UTC, datetime

import httpx
import pytest
from blueprint import load_example
from release_signing import generate_keypair, sign

from control.drivers.base import DriverError, RestoreRefused


def wait_engine(probe, seconds: int = 90) -> None:
    deadline = time.monotonic() + seconds
    while (health := probe.health()).get("engine") != "ok":
        assert time.monotonic() < deadline, health
        time.sleep(2)


def wait_sql(probe, query: str, want: str, seconds: int = 120) -> None:
    deadline = time.monotonic() + seconds
    while (got := probe.sql(query)) != want:
        assert time.monotonic() < deadline, f"{query}: {got}, chờ {want}; {probe.sql('SELECT status, reason FROM runtime.workflow_run')}"
        time.sleep(2)


class Shop:
    """Doanh nghiệp Minh Phát trên một bản chạy, đơn xong ngay khi tạo ở phần mềm nguồn."""

    WAITING = "SELECT count(*) FROM runtime.approval WHERE status = 'open'"
    ORDERS = "SELECT count(*) FROM fake_source.record WHERE entity = 'order'"
    OPEN = "SELECT count(*) FROM runtime.workflow_run WHERE ended_at IS NULL"

    def __init__(self, driver, spec, probe):
        self.private, public = generate_keypair()
        self.probe, self.spec = probe, replace(spec, release_public_keys=(public,))
        driver.create(self.spec)
        wait_engine(probe)
        design = load_example("minh-phat")
        design["workflows"]["wf_quick_order"]["steps"]["order"]["next"] = "done"
        self.post("release", seq=1, version=1, slug="thu", blueprint=design, accepted_before=True)

    def post(self, path: str, **payload) -> dict:
        payload = {"instance_id": self.spec.instance_id, "issued_at": datetime.now(UTC).isoformat(), **payload}
        r = httpx.post(f"{self.probe.url}/internal/{path}", json=sign(payload, self.private).model_dump(), timeout=60)
        assert r.status_code == 200, r.text
        return r.json()

    def open_run(self) -> None:
        """Một đơn đã tạo xong, và một đơn 8% đang chờ Trưởng phòng duyệt. Hồ sơ chờ viết thẳng vào CSDL: lệnh chạy thử bấm
        duyệt hộ nên không để lại hồ sơ dở, còn worker thì tự nhận những hồ sơ chưa được bắt đầu."""
        tried = self.post("command", command="trial", args={"workflow_id": "wf_quick_order", "values": {"discount": 3}})
        assert tried["status"] == "done", tried
        self.probe.sql("INSERT INTO runtime.workflow_run (id, request_id, workflow_id, release_seq, org_unit_id, requester, input, status, started_at) "
                       "SELECT gen_random_uuid(), 'do', workflow_id, 1, org_unit_id, requester, input || '{\"discount\": 8}', 'starting', "
                       "now() - interval '1 day' FROM runtime.workflow_run")
        wait_sql(self.probe, self.WAITING, "1")
        assert self.probe.sql(self.ORDERS) == "1"

    def approve(self) -> None:
        """Duyệt trong lúc không ai nhắc được luồng: worker tự thấy ở lần quét sau. Xong thì có đúng một đơn mới."""
        self.probe.sql("""UPDATE runtime.approval SET status = 'approved', decisions = '[{"by": "x", "decision": "approved"}]' WHERE status = 'open'""")
        wait_sql(self.probe, self.OPEN, "0")
        assert self.probe.sql("SELECT string_agg(DISTINCT status, ',') FROM runtime.workflow_run") == "done"
        assert self.probe.sql(self.ORDERS) == "2"


class DriverContract:
    def test_restore_keeps_open_runs_in_step(self, driver, spec, probe):
        """Hồ sơ và Temporal quay về cùng một lúc: đã duyệt sau khi sao lưu thì khôi phục xong lại chờ duyệt, và duyệt lại được."""
        shop = Shop(driver, spec, probe)
        shop.open_run()
        name = driver.backup(spec.project, "nang-cap")
        shop.approve()
        driver.restore(spec.project, name)
        driver.create(shop.spec)
        wait_engine(probe)
        assert (probe.sql(shop.WAITING), probe.sql(shop.ORDERS)) == ("1", "1")
        shop.approve()

    def test_upgrade_with_an_open_run(self, driver, spec, probe, newer):
        shop = Shop(driver, spec, probe)
        shop.open_run()
        driver.create(replace(shop.spec, bundle_version=newer))
        wait_engine(probe)
        assert probe.health()["bundle_version"] == newer and probe.sql(shop.WAITING) == "1"
        shop.approve()

    def test_backup_then_restore_brings_data_back(self, driver, spec, probe):
        driver.create(spec)
        probe.sql("CREATE TABLE t AS SELECT 'cũ'::text v")
        name = driver.backup(spec.project, "nang-cap")
        assert name.endswith("-nang-cap.sql.gz")
        assert [b.name for b in driver.list_backups(spec.project) if b.size > 0][0] == name
        probe.sql("UPDATE t SET v = 'mới'")

        driver.restore(spec.project, name)
        assert probe.sql("SELECT v FROM t") == "cũ"
        assert probe.health()["status"] == "ok"  # api tự nối lại, không cần khởi động lại
        assert probe.sql("SELECT datname FROM pg_database WHERE datname LIKE 'app%'") == "app"

    def test_restore_refuses_bad_files(self, driver, spec, probe):  # Điểm soát 3
        driver.create(spec)
        probe.sql("CREATE TABLE t AS SELECT 'còn'::text v")
        good = driver.backup(spec.project, "go")
        cut, other, broken = "20260101T000000Z.sql.gz", "20260102T000000Z.sql.gz", "20260103T000000Z.sql.gz"
        probe.backup_sh(
            f"cd /backups && head -c 300 {good} > {cut} && "
            f"gunzip -c {good} | sed 's/{spec.instance_id}/ban-chay-khac/' | gzip > {other} && "
            f"(gunzip -c {good}; echo 'CÂU SAI;') | gzip > {broken}")
        for name in (cut, other, broken, "khong-co.sql.gz", "20260104T000000Z.sql.gz", "../x.sql.gz", "a b", "-rf", ""):
            with pytest.raises(RestoreRefused):
                driver.restore(spec.project, name)
        assert probe.sql("SELECT v FROM t") == "còn" and probe.health()["status"] == "ok"

        # Lỗi của PostgreSQL trích cả dữ liệu trong dòng hỏng; lý do này đi vào nhật ký không xóa được.
        personal = "20260105T000000Z.sql.gz"
        probe.backup_sh(f"cd /backups && (gunzip -c {good}; echo 'CREATE TABLE public.khach (sdt text UNIQUE);'; "
                        f"echo \"INSERT INTO public.khach VALUES ('0901234567'), ('0901234567');\") | gzip > {personal}")
        with pytest.raises(RestoreRefused) as e:
            driver.restore(spec.project, personal)
        assert "0901234567" not in str(e.value) and "23505" in str(e.value)
        assert probe.sql("SELECT datname FROM pg_database WHERE datname LIKE 'app%'") == "app"

    def test_stop_then_create_keeps_data(self, driver, spec, probe):
        driver.create(spec)
        probe.sql("CREATE TABLE t AS SELECT 'còn'::text v")
        driver.stop(spec.project)
        assert driver.status(spec.project) in ("stopped", "missing")
        with pytest.raises(DriverError):
            driver.backup(spec.project, "go")
        driver.create(spec)
        assert driver.status(spec.project) == "running" and probe.sql("SELECT v FROM t") == "còn"

    def test_missing_version_leaves_instance_alone(self, driver, spec, probe):
        driver.create(spec)
        with pytest.raises(DriverError):
            driver.create(replace(spec, bundle_version="khong-co"))
        assert probe.health()["bundle_version"] == spec.bundle_version

    def test_back_to_a_version_without_engine(self, driver, spec, probe, engineless):
        driver.create(spec)
        wait_engine(probe)
        probe.sql("CREATE TABLE t AS SELECT 'còn'::text v")
        driver.create(replace(spec, bundle_version=engineless))
        assert driver.status(spec.project) == "running" and probe.health()["bundle_version"] == engineless
        # Temporal và worker không còn chạy: không ai còn nối vào database bằng role của Temporal.
        assert probe.sql("SELECT count(*) FROM pg_stat_activity WHERE usename LIKE 'temporal%'") == "0"
        driver.create(spec)
        wait_engine(probe)
        assert probe.sql("SELECT v FROM t") == "còn"

    def test_restore_a_backup_from_before_the_engine(self, driver, spec, probe, engineless):
        driver.create(replace(spec, bundle_version=engineless))
        probe.sql("CREATE TABLE t AS SELECT 'cũ'::text v")
        name = driver.backup(spec.project, "nang-cap")
        driver.create(spec)
        wait_engine(probe)
        driver.restore(spec.project, name)
        driver.create(spec)
        wait_engine(probe)
        assert probe.sql("SELECT v FROM t") == "cũ"

    def test_destroy_keeps_or_forgets_data(self, driver, spec, probe):
        driver.destroy(spec.project, remove_data=True)  # chưa từng tạo: không phải lỗi
        driver.create(spec)
        probe.sql("CREATE TABLE t AS SELECT 'còn'::text v")
        driver.destroy(spec.project, remove_data=False)
        assert driver.status(spec.project) in ("stopped", "missing")  # Coolify giữ lại dịch vụ, chỉ dừng
        driver.create(spec)
        assert probe.sql("SELECT v FROM t") == "còn"  # mật khẩu cũ vẫn mở được
        driver.destroy(spec.project, remove_data=True)
        driver.destroy(spec.project, remove_data=True)
        driver.create(spec)
        assert probe.sql("SELECT to_regclass('t') IS NULL") == "t"
