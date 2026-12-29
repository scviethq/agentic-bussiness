"""Bộ test chung cho mọi driver. File test của từng driver kế thừa DriverContract và khai bốn fixture:

driver  driver thật
spec    InstanceSpec riêng cho test, tự dọn sau khi xong
probe   nhìn vào bản chạy: sql(câu lệnh) chạy trên CSDL; backup_sh(lệnh) chạy trong container sao lưu; health()
engineless  số phiên bản chưa có bộ máy (0.3.0 trở về trước), image đã có sẵn
"""
import time
from dataclasses import replace

import pytest

from control.drivers.base import DriverError, RestoreRefused


def wait_engine(probe, seconds: int = 90) -> None:
    deadline = time.monotonic() + seconds
    while (health := probe.health()).get("engine") != "ok":
        assert time.monotonic() < deadline, health
        time.sleep(2)


class DriverContract:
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
