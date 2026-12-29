"""Chạy trên một Coolify thật, bỏ qua theo mặc định: uv run pytest -m coolify. Cách chuẩn bị ở docs/van-hanh/coolify.md.

Cần các biến COOLIFY_TEST_{URL,TOKEN,SERVER,PROJECT,ENVIRONMENT,DOMAIN,IMAGE_PREFIX}, và COOLIFY_TEST_PROXY_{NETWORK,
ENTRYPOINT,CERT_RESOLVER} khi server có Traefik riêng. Kho phải có sẵn các image test, next, next-broken và 0.3.0.
Chỉ tạo và xóa những dịch vụ có tên bắt đầu bằng biz-e2e-.
"""
import base64
import importlib.util
import os
import shlex
import threading
import time
import uuid
from dataclasses import replace

import httpx
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from control.drivers.base import DriverError, InstanceSpec, Untouched
from control.drivers.coolify import CoolifyDriver
from control.drivers.coolify_compose import Route
from control.models import Server

from .harness import PREFIX, REPO, create_and_publish, health, press, project, wait_idle, wait_until

pytestmark = pytest.mark.coolify
_file = importlib.util.spec_from_file_location("driver_contract", REPO / "control/tests/driver_contract.py")
_contract = importlib.util.module_from_spec(_file)
_file.loader.exec_module(_contract)
SERVER = "vn-test"


def option(name: str) -> str:
    return os.environ[f"COOLIFY_TEST_{name}"]


def route() -> dict[str, str]:
    given = {k: os.environ.get(f"COOLIFY_TEST_PROXY_{k.upper()}") for k in ("network", "entrypoint", "cert_resolver")}
    return {k: v for k, v in given.items() if v}


@pytest.fixture(scope="session")
def coolify():
    driver = CoolifyDriver(option("URL"), option("TOKEN"), option("SERVER"), option("PROJECT"), option("ENVIRONMENT"),
                           REPO / "bundle", Route(**route()))

    def clean() -> None:
        for name in {s["name"] for s in driver._call("GET", "/services").json() if s["name"].startswith(PREFIX)}:
            driver.destroy(name, remove_data=True)

    clean()
    yield driver
    clean()


class CoolifyProbe:
    def __init__(self, driver, project: str, url: str):
        self.driver, self.project, self.url = driver, project, url

    def backup_sh(self, script: str) -> str:
        if len(script) > 120:  # Coolify chỉ nhận lệnh ngắn: gửi script theo từng khúc rồi mới chạy
            packed = base64.b64encode(script.encode()).decode()
            self.driver.run(self.project, ["sh", "-c", ": >/tmp/s"])
            for i in range(0, len(packed), 130):
                self.driver.run(self.project, ["sh", "-c", f"printf %s {packed[i:i + 130]} >>/tmp/s"])
            script = "base64 -d /tmp/s | sh"
        return self.driver.run(self.project, ["sh", "-c", script])

    def sql(self, query: str) -> str:
        return self.backup_sh(shlex.join(["psql", "-v", "ON_ERROR_STOP=1", "-tAc", query])).strip()

    def health(self) -> dict:
        return httpx.get(f"{self.url}/api/health", timeout=10).json()


class TestContract(_contract.DriverContract):
    @pytest.fixture
    def driver(self, coolify):
        return coolify

    @pytest.fixture
    def spec(self, coolify):
        name = f"{PREFIX.removeprefix('biz-')}{uuid.uuid4().hex[:8]}"
        s = InstanceSpec(project=project(name), instance_id=str(uuid.uuid4()), business_name='Xưởng #1 "A" $5', port=None,
                         bundle_version="test", release_public_keys=("khoa",), image_prefix=option("IMAGE_PREFIX"),
                         url=f"https://{name}.{option('DOMAIN')}")
        yield s
        coolify.destroy(s.project, remove_data=True)

    @pytest.fixture
    def probe(self, coolify, spec):
        return CoolifyProbe(coolify, spec.project, spec.url)

    @pytest.fixture
    def newer(self) -> str:
        return "next"

    @pytest.fixture
    def engineless(self) -> str:
        return "0.3.0"  # bản đã phát hành, có thật trên kho

    def test_business_name_arrives_unchanged(self, driver, spec, probe):  # Điểm soát 12
        driver.create(spec)
        assert probe.health()["business_name"] == spec.business_name
        assert "Xưởng #1 &quot;A&quot; $5" in httpx.get(spec.url, timeout=10).text


    def test_backups_can_be_restored_while_the_api_is_broken(self, driver, spec, probe):
        """Đây là lúc người dùng cần nút Khôi phục nhất."""
        driver.create(spec)
        probe.sql("CREATE TABLE t AS SELECT 'còn'::text v")
        good = driver.backup(spec.project, "go")
        probe.sql("DROP TABLE t")
        with pytest.raises(DriverError) as e:
            driver.create(replace(spec, bundle_version="next-broken"))
        assert not isinstance(e.value, Untouched)
        assert httpx.get(f"{spec.url}/api/health", timeout=10).status_code == 502
        assert good in [b.name for b in driver.list_backups(spec.project)]
        driver.restore(spec.project, good)
        driver.create(spec)
        assert probe.sql("SELECT v FROM t") == "còn" and probe.health()["bundle_version"] == "test"


@pytest.fixture(scope="module")
def env(env, coolify):
    """Trung tâm điều khiển của bộ test, nhưng server mặc định là server Coolify."""
    engine = sa.create_engine(env["DATABASE_URL"])
    with Session(engine) as s:
        s.add(Server(key=SERVER, name="Server thử", driver="coolify", country="VN", base_domain=option("DOMAIN"),
                     image_prefix=option("IMAGE_PREFIX"), coolify_url=option("URL"), coolify_server_uuid=option("SERVER"),
                     coolify_project_uuid=option("PROJECT"), coolify_environment=option("ENVIRONMENT"),
                     **{f"proxy_{k}": v for k, v in route().items()}))
        s.commit()
    engine.dispose()
    return {**env, "DEFAULT_SERVER": SERVER, "COOLIFY_TOKEN_VN_TEST": option("TOKEN")}


class Watch(threading.Thread):
    """Mở trang của một bản chạy liên tục, ghi lại những lần không mở được."""

    def __init__(self, url: str):
        super().__init__(daemon=True)
        self.url, self.stop, self.failures, self.count = url, threading.Event(), [], 0

    def run(self):
        # Thử nối lại: mạng từ máy chạy test tới server có lúc rớt. Bản chạy ngừng thì Traefik vẫn nhận kết nối rồi trả
        # lỗi, nên gián đoạn thật vẫn bị ghi lại.
        with httpx.Client(transport=httpx.HTTPTransport(retries=3), timeout=5) as http:
            while not self.stop.wait(0.5):
                self.count += 1
                try:
                    http.get(f"{self.url}/api/health", headers={"Connection": "close"}).raise_for_status()
                except httpx.HTTPError as e:
                    self.failures.append((time.time(), repr(e)))


@pytest.mark.xdist_group("coolify-scenario")
def test_two_businesses_on_the_server(control, worker, coolify):
    a, b = create_and_publish(control, "a"), create_and_publish(control, "b")
    inst_a, inst_b = wait_idle(control, a, 600), wait_idle(control, b, 600)
    for inst in (inst_a, inst_b):
        assert (inst["status"], inst["port"] if "port" in inst else None) == ("running", None), inst["status_reason"]
    pa, pb = CoolifyProbe(coolify, project(a), inst_a["url"]), CoolifyProbe(coolify, project(b), inst_b["url"])
    assert pa.health()["instance_id"] != pb.health()["instance_id"]
    assert pa.health()["release_version"] == pb.health()["release_version"] == 1

    # Dữ liệu và mạng tách riêng: từ A không nối được tới db của B, còn db của chính A thì nối được.
    pa.sql("CREATE TABLE don_hang AS SELECT 7 AS x")
    assert pb.sql("SELECT to_regclass('don_hang') IS NULL") == "t"
    ip_a, ip_b = (p.backup_sh("getent hosts db").split()[0] for p in (pa, pb))
    assert ip_a != ip_b
    assert "ok" in pa.backup_sh(f"pg_isready -t 3 -h {ip_a} >/dev/null && echo ok")
    assert "ok" not in pa.backup_sh(f"pg_isready -t 3 -h {ip_b} >/dev/null && echo ok || echo khong")

    # Nâng A bằng bản hỏng: A tự lùi, B không gián đoạn.
    watch = Watch(inst_b["url"])
    watch.start()
    control.ship("next-broken")
    press(control, a, "upgrade")
    inst = wait_idle(control, a, 1500)
    watch.stop.set()
    watch.join()
    assert (inst["status"], inst["bundle_version"]) == ("running", "test"), inst["status_reason"]
    assert "Nâng lên next-broken không được, đã lùi về test" in inst["status_reason"]
    assert option("TOKEN") not in str(inst) and pa.health()["bundle_version"] == "test"
    assert pa.sql("SELECT x FROM don_hang") == "7"
    assert watch.count > 20 and watch.failures == []

    # Khôi phục A về trước lần nâng cấp.
    pa.sql("UPDATE don_hang SET x = 8")
    backups = control.http.get(f"/businesses/{a}/backups").json()
    before = next(x for x in backups if x["label"] == "nang-cap")
    press(control, a, "restore", backup=before["name"], confirm_name=f"Công ty {a}")
    inst = wait_idle(control, a, 900)
    assert (inst["status"], inst["status_reason"]) == ("running", None) and pa.sql("SELECT x FROM don_hang") == "7"

    # Tắt trung tâm: cả hai vẫn mở được.
    control.kill()
    worker.kill()
    assert health(inst_a["url"])["status"] == health(inst_b["url"])["status"] == "ok"


@pytest.mark.xdist_group("coolify-worker")
def test_missing_image_then_worker_killed_mid_upgrade(control, worker, coolify):
    slug = create_and_publish(control, "k")
    inst = wait_idle(control, slug, 600)
    assert inst["status"] == "running", inst["status_reason"]
    probe = CoolifyProbe(coolify, project(slug), inst["url"])
    first = probe.health()["deploy_id"]

    # Điểm soát 2: image chưa đẩy lên kho thì bản đang chạy còn nguyên, không bị dựng lại.
    control.ship("chua-day-len")
    press(control, slug, "upgrade")
    inst = wait_idle(control, slug, 600)
    assert (inst["status"], inst["bundle_version"]) == ("running", "test")
    assert inst["status_reason"].startswith("Chưa nâng lên chua-day-len được, bản chạy vẫn ở test.")
    assert probe.health()["deploy_id"] == first

    # Điểm soát 5: worker chết đúng lúc container đang được thay.
    control.ship("next")
    press(control, slug, "upgrade")
    wait_until(lambda: httpx.get(inst["url"], timeout=10).status_code != 200, timeout=200, every=0.2)
    worker.kill()
    worker.restart()
    inst = wait_idle(control, slug, 1500)
    assert (inst["status"], inst["bundle_version"]) in (("running", "next"), ("running", "test")), inst["status_reason"]
    assert probe.health()["bundle_version"] == inst["bundle_version"]


@pytest.mark.xdist_group("coolify-pause")
def test_pause_remove_rebuild_on_the_server(control, worker, coolify):
    slug = create_and_publish(control, "p")
    inst = wait_idle(control, slug, 600)
    assert inst["status"] == "running", inst["status_reason"]
    probe = CoolifyProbe(coolify, project(slug), inst["url"])
    probe.sql("CREATE TABLE don_hang AS SELECT 7 AS x")
    for away, back in ((("pause", {}), "resume"), (("remove", {"confirm_name": f"Công ty {slug}"}), "rebuild")):
        press(control, slug, away[0], **away[1])
        inst = wait_idle(control, slug, 600)
        assert inst["status"] in ("paused", "removed"), inst["status_reason"]
        assert httpx.get(inst["url"] or probe.url, timeout=10).status_code in (404, 502, 503)
        press(control, slug, back)
        inst = wait_idle(control, slug, 600)
        assert inst["status"] == "running", inst["status_reason"]
        assert probe.sql("SELECT x FROM don_hang") == "7"
