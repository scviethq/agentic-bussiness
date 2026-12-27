"""Chạy thật cả đường: control api, worker, Temporal, Docker. Chạy riêng: uv run pytest tests/e2e -m e2e -q

Test dùng Temporal, database, khoảng port và thư mục .runtime riêng nên không đụng tới bản đang phát triển.
"""
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa
from release_signing import generate_keypair

from control.db import run_migrations
from control.drivers.local_compose import LocalComposeDriver

pytestmark = [pytest.mark.e2e, pytest.mark.xdist_group("e2e")]

REPO = Path(__file__).resolve().parents[2]
ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL", "postgresql+psycopg://dev:dev@localhost:55433/postgres")
PREFIX = "biz-e2e-"
PORTS = (21000, 21099)


def docker(*args: str, check: bool = True) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check).stdout.strip()


def wait_until(ready, timeout: float, every: float = 1) -> None:
    deadline = time.monotonic() + timeout
    while not ready():
        assert time.monotonic() < deadline, f"Chờ quá {timeout} giây"
        time.sleep(every)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def accepts(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


# ---- những gì Docker đang giữ cho các dự án biz-e2e-* ----

def leftovers() -> list[str]:
    label = '{{.Label "com.docker.compose.project"}}'
    found = [f"container {n}" for n in docker("ps", "-a", "--format", label).split() if n.startswith(PREFIX)]
    found += [f"volume {n}" for n in docker("volume", "ls", "--format", label).split() if n.startswith(PREFIX)]
    return found + [f"mạng {n}" for n in docker("network", "ls", "--format", label).split() if n.startswith(PREFIX)]


def clean_up(runtime_dir: Path) -> None:
    driver = LocalComposeDriver(bundle_dir=REPO / "bundle", runtime_dir=runtime_dir)
    for project in {x.split()[-1] for x in leftovers()}:
        driver.destroy(project, remove_data=True)
        # Lần chạy trước bị ngắt thì .env đã mất, compose không biết tên volume: xóa theo nhãn.
        for volume in docker("volume", "ls", "-q", "--filter", f"label=com.docker.compose.project={project}").split():
            docker("volume", "rm", volume)


def container(project: str, service: str) -> str:
    ids = docker("ps", "-aq", "--filter", f"label=com.docker.compose.project={project}",
                 "--filter", f"label=com.docker.compose.service={service}").split()
    assert len(ids) == 1, f"{project}/{service}: {len(ids)} container"
    return ids[0]


def networks(project: str, service: str) -> dict[str, str]:
    raw = json.loads(docker("inspect", "-f", "{{json .NetworkSettings.Networks}}", container(project, service)))
    return {name: n["IPAddress"] for name, n in raw.items()}


def psql(project: str, sql: str) -> str:
    return docker("exec", container(project, "db"), "psql", "-U", "app", "-d", "app", "-tAc", sql)


# ---- control plane dưới dạng tiến trình con ----

class Process:
    def __init__(self, args: list[str], env: dict, log: Path):
        self.args, self.env, self.log = args, env, log
        self.start()

    def start(self) -> None:
        with self.log.open("a") as out:
            self.proc = subprocess.Popen([sys.executable, "-m", *self.args], cwd=REPO, env=self.env,
                                         stdout=out, stderr=subprocess.STDOUT)

    def kill(self) -> None:
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGKILL)
        self.proc.wait()

    restart = start


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("e2e")
    clean_up(tmp / "instances")
    db_name = f"test_e2e_{uuid.uuid4().hex[:12]}"
    admin = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{db_name}"'))
    temporal = None
    try:
        url = ADMIN_URL.rsplit("/", 1)[0] + f"/{db_name}"
        run_migrations(url)
        temporal = docker("run", "-d", "--rm", "-p", "127.0.0.1:0:7233", "temporalio/temporal:1.10.2",
                          "server", "start-dev", "--ip", "0.0.0.0")
        address = docker("port", temporal, "7233").splitlines()[0]
        wait_until(lambda: "SERVING" in docker("exec", temporal, "temporal", "operator", "cluster", "health",
                                               check=False), timeout=60)
        private, public = generate_keypair()
        yield {**os.environ, "DATABASE_URL": url, "TEMPORAL_ADDRESS": address,
               "CONTROL_ADMIN_TOKEN": secrets.token_urlsafe(16), "BOOTSTRAP_ADMIN_EMAIL": "admin@example.vn",
               "SIGNING_PRIVATE_KEY": private, "SIGNING_PUBLIC_KEYS": public, "RUNTIME_DIR": str(tmp / "instances"),
               "PORT_RANGE": json.dumps(PORTS), "BUNDLE_VERSION": "test", "LOG_DIR": str(tmp)}
    finally:
        clean_up(tmp / "instances")
        if temporal:
            docker("rm", "-fv", temporal, check=False)
        with admin.connect() as c:
            c.execute(sa.text(f'DROP DATABASE "{db_name}" WITH (FORCE)'))
        admin.dispose()
    assert leftovers() == []
    assert [p for p in range(PORTS[0], PORTS[0] + 10) if accepts(p)] == []


@pytest.fixture
def control(env):
    port = free_port()
    p = Process(["uvicorn", "--factory", "control.api:build_app", "--port", str(port)], env, Path(env["LOG_DIR"], "api.log"))
    p.http = httpx.Client(base_url=f"http://127.0.0.1:{port}/api", timeout=20,
                          headers={"Authorization": f"Bearer {env['CONTROL_ADMIN_TOKEN']}"})
    try:
        wait_until(lambda: accepts(port), timeout=30)
        yield p
    finally:
        p.kill()
        p.http.close()


@pytest.fixture
def worker(env):
    p = Process(["control.worker"], env, Path(env["LOG_DIR"], "worker.log"))
    yield p
    p.kill()


def create_and_publish(control, slug: str) -> str:
    r = control.http.post("/businesses", json={"name": f"Công ty {slug}", "slug": slug, "business_types": ["wholesale"],
                                               "modules": ["sales", "inventory"]})
    assert r.status_code == 201, r.text
    assert control.http.post(f"/businesses/{slug}/publish").status_code == 202
    return slug


def instance(control, slug: str) -> dict:
    inst = control.http.get(f"/businesses/{slug}").json()["instance"]
    assert inst["status"] != "error", inst["status_reason"]
    return inst


def health(url: str) -> dict:
    return httpx.get(f"{url}/api/health", timeout=10).json()


def test_two_businesses_isolated_and_survive_control_shutdown(control, worker):
    slugs = [create_and_publish(control, "e2e-a"), create_and_publish(control, "e2e-b")]
    wait_until(lambda: all(instance(control, s)["status"] == "running" for s in slugs), timeout=300)
    url_a, url_b = (instance(control, s)["url"] for s in slugs)
    a, b = (f"{PREFIX}{x}-live" for x in "ab")

    ha, hb = health(url_a), health(url_b)
    assert url_a != url_b and ha["instance_id"] != hb["instance_id"]
    assert ha["release_version"] == hb["release_version"] == 1
    assert (ha["business_name"], hb["business_name"]) == ("Công ty e2e-a", "Công ty e2e-b")

    # Hai mạng khác nhau, db không mở port ra ngoài.
    assert not networks(a, "db").keys() & networks(b, "db").keys()
    assert docker("inspect", "-f", "{{json .HostConfig.PortBindings}}", container(a, "db")) in ("{}", "null")

    # Ghi ở A: B không thấy. Từ trong A không nối được tới db của B, còn db của chính A thì nối được.
    psql(a, "CREATE TABLE chi_o_a (x int)")
    assert psql(b, "SELECT to_regclass('chi_o_a') IS NULL") == "t"
    connect = "import socket,sys; s=socket.socket(); s.settimeout(3); sys.exit(s.connect_ex((sys.argv[1], 5432)) != 0)"

    def reaches(ip: str) -> bool:
        return subprocess.run(["docker", "exec", container(a, "api"), "python", "-c", connect, ip],
                              capture_output=True).returncode == 0

    assert reaches(*networks(a, "db").values())
    assert not reaches(*networks(b, "db").values())

    # Tắt trung tâm: cả hai vẫn mở được.
    control.kill()
    worker.kill()
    assert health(url_a)["status"] == health(url_b)["status"] == "ok"


def test_worker_killed_mid_provision_resumes_without_duplicates(control, worker):
    slug, project = create_and_publish(control, "e2e-c"), f"{PREFIX}c-live"
    wait_until(lambda: docker("ps", "-aq", "--filter", f"label=com.docker.compose.project={project}"), timeout=120, every=0.2)
    assert instance(control, slug)["status"] == "provisioning"
    worker.kill()
    worker.restart()
    # Đủ thời gian, vì heartbeat phát hiện worker chết sau 30 giây.
    wait_until(lambda: instance(control, slug)["status"] == "running", timeout=300)
    for service in ("db", "api", "web", "backup"):
        container(project, service)  # đúng một container mỗi dịch vụ
    assert health(instance(control, slug)["url"])["release_version"] == 1
    assert control.http.get(f"/businesses/{slug}").json()["release_version"] == 1
