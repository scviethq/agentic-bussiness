"""Dựng cả gói bằng Docker Compose thật. Chạy riêng: uv run pytest bundle/tests -m docker -q"""
import shutil
import socket
import subprocess
import time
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


def test_image_holds_only_what_the_instance_runs(stack):
    """Image giao cho khách: không mã control plane, không tài liệu, không .env, không tên khách khác."""
    out = stack.compose("exec", "-T", "api", "sh", "-c", "cd /app && find . -type f -not -name '*.pyc'").stdout.split()
    assert "./bundle/api/alembic.ini" in out
    assert [f for f in out if not f.startswith("./bundle/api/")] == []
    assert stack.compose("exec", "-T", "api", "python", "-c", "import control", check=False).returncode != 0


def test_new_business_does_not_change_the_image():
    """Thư mục .runtime của business mới không được làm image đóng gói lại."""
    tag = f"agentic/instance-api:layers-{uuid.uuid4().hex[:8]}"
    runtime = BUNDLE.parent / ".runtime" / "instances" / f"biz-test-{uuid.uuid4().hex[:8]}-live"

    def layers() -> str:
        subprocess.run(["docker", "build", "-q", "-t", tag, "-f", str(BUNDLE / "api" / "Dockerfile"), str(BUNDLE.parent)],
                       capture_output=True, text=True, check=True)
        return subprocess.run(["docker", "image", "inspect", "-f", "{{json .RootFS.Layers}}", tag],
                              capture_output=True, text=True, check=True).stdout

    try:
        before = layers()
        runtime.mkdir(parents=True)
        (runtime / ".lock").touch()
        assert layers() == before
    finally:
        shutil.rmtree(runtime, ignore_errors=True)
        subprocess.run(["docker", "image", "rm", tag], capture_output=True)


def test_web_follows_api_to_a_new_address(stack):
    """api khởi động lại và nhận IP khác thì trang vẫn gọi được, không 502."""
    def api_ip() -> str:
        cid = stack.compose("ps", "-aq", "api").stdout.strip()
        return subprocess.run(
            ["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", cid],
            capture_output=True, text=True, check=True).stdout.strip()

    old, squatter = api_ip(), f"{stack.project}-squatter"
    try:
        stack.compose("stop", "-t", "2", "api")
        subprocess.run(["docker", "run", "-d", "--rm", "--name", squatter, "--network", f"{stack.project}_default",
                        "postgres:17-alpine", "sleep", "120"], capture_output=True, check=False)
        stack.compose("start", "api")
        assert api_ip() != old
        deadline, code = time.monotonic() + 30, None
        while code != 200 and time.monotonic() < deadline:
            time.sleep(1)
            code = httpx.get(f"http://127.0.0.1:{stack.port}/api/health", timeout=8).status_code
        assert code == 200
    finally:
        subprocess.run(["docker", "rm", "-fv", squatter], capture_output=True)


def test_only_named_volumes(stack):
    """Volume không tên bị bỏ lại mỗi lần gỡ bản chạy mà giữ dữ liệu."""
    mounted = set()
    for service in ("db", "api", "web", "backup"):
        cid = stack.compose("ps", "-q", service).stdout.strip()
        mounted |= set(subprocess.run(
            ["docker", "inspect", "-f", '{{range .Mounts}}{{if eq .Type "volume"}}{{.Name}} {{end}}{{end}}', cid],
            capture_output=True, text=True, check=True).stdout.split())
    assert mounted == {f"{stack.project}_pgdata", f"{stack.project}_backups"}
