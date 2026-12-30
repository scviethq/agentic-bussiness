"""Công cụ cho test chạy thật cả đường: control api, worker, Temporal, Docker.

Mỗi tiến trình pytest-xdist có Temporal, database, khoảng port, thư mục .runtime và tiền tố tên riêng, nên các file test
chạy song song được và không đụng tới bản đang phát triển.
"""
import json
import os
import random
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

from control.drivers.local_compose import LocalComposeDriver

REPO = Path(__file__).resolve().parents[2]
WORKER = os.environ.get("PYTEST_XDIST_WORKER", "gw0")
SLUG = f"e2e-{WORKER}-"
PREFIX = f"biz-{SLUG}"
FIRST_PORT = 21000 + 20 * int(WORKER.removeprefix("gw"))
PORTS = (FIRST_PORT, FIRST_PORT + 19)


def docker(*args: str, check: bool = True) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check).stdout.strip()


def wait_until(ready, timeout: float, every: float = 1) -> None:
    deadline = time.monotonic() + timeout
    while not ready():
        assert time.monotonic() < deadline, f"Chờ quá {timeout} giây"
        time.sleep(every)


def free_port() -> int:
    """Ngoài khoảng hệ điều hành tự cấp, để tiến trình khác không vô tình lấy mất trước khi Docker kịp dùng."""
    while True:
        port = random.randint(30000, 39999)
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)):
                return port


def accepts(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


# ---- những gì Docker đang giữ cho các dự án của tiến trình test này ----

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


def project(slug: str) -> str:
    return f"biz-{slug}-live"


def create_and_publish(control, name: str) -> str:
    slug = SLUG + name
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


def wait_idle(control, slug: str, timeout: float = 300) -> dict:
    """Chờ thao tác đang chạy xong, trả thông tin bản chạy."""
    def state() -> dict:
        return control.http.get(f"/businesses/{slug}").json()["instance"]

    wait_until(lambda: state()["operation"] is None, timeout=timeout, every=0.5)
    return state()


def press(control, slug: str, operation: str, **body) -> None:
    r = control.http.post(f"/businesses/{slug}/{operation}", json=body or None)
    assert r.status_code == 202, r.text
