"""Dựng cả gói bằng Docker Compose thật. Chạy riêng: uv run pytest bundle/tests -m docker -q"""
import socket
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest

pytestmark = pytest.mark.docker

BUNDLE = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@dataclass
class Stack:
    project: str
    port: int
    instance_id: str
    business_name: str
    env_file: Path

    def compose(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        cmd = ["docker", "compose", "-p", self.project, "--env-file", str(self.env_file),
               "-f", str(BUNDLE / "compose.yaml"), "-f", str(BUNDLE / "compose.local.yaml"), *args]
        return subprocess.run(cmd, capture_output=True, text=True, check=check)


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    hexid = uuid.uuid4().hex[:8]
    env_file = tmp_path_factory.mktemp("bundle") / ".env"
    s = Stack(project=f"test-bundle-{hexid}", port=free_port(), instance_id=f"inst-{hexid}",
              business_name="Công ty Thử", env_file=env_file)
    env_file.write_text(
        f"INSTANCE_ID={s.instance_id}\nBUSINESS_NAME={s.business_name}\nDB_PASSWORD={uuid.uuid4().hex}\n"
        f"RELEASE_PUBLIC_KEYS=\nBUNDLE_VERSION=test\nWEB_PORT={s.port}\n",
        encoding="utf-8",
    )
    try:
        up = s.compose("up", "-d", "--build", "--wait", check=False)
        assert up.returncode == 0, up.stderr[-3000:]
        yield s
    finally:
        s.compose("down", "-v", check=False)


def test_health_through_web(stack):
    assert httpx.get(f"http://127.0.0.1:{stack.port}/api/health").json()["instance_id"] == stack.instance_id


def test_db_not_published(stack):
    # compose v2.30 in ":0" cho cổng không publish; soát luôn port binding thật của container.
    assert stack.compose("port", "db", "5432", check=False).stdout.strip() in ("", ":0")
    cid = stack.compose("ps", "-q", "db").stdout.strip()
    bindings = subprocess.run(["docker", "inspect", "-f", "{{json .HostConfig.PortBindings}}", cid],
                              capture_output=True, text=True, check=True).stdout.strip()
    assert bindings in ("{}", "null")


def test_backup_now_writes_dump(stack):
    out = stack.compose("exec", "-T", "backup", "backup.sh", "now").stdout.strip()
    assert out.endswith(".sql.gz")
    assert stack.compose("exec", "-T", "backup", "test", "-s", out, check=False).returncode == 0


def test_page_shows_business_name(stack):
    assert f"<title>{stack.business_name}</title>" in httpx.get(f"http://127.0.0.1:{stack.port}/").text


def test_web_published_on_loopback_only(stack):
    assert stack.compose("port", "web", "80").stdout.strip() == f"127.0.0.1:{stack.port}"
