"""Dựng cả gói bằng Docker Compose thật. Chạy riêng: uv run pytest bundle/tests -m docker -q"""
import random
import socket
import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest

pytestmark = [pytest.mark.docker, pytest.mark.xdist_group("stack")]

BUNDLE = Path(__file__).resolve().parents[1]


def free_port() -> int:
    """Ngoài khoảng hệ điều hành tự cấp, để tiến trình khác không vô tình lấy mất trước khi Docker kịp dùng."""
    while True:
        port = random.randint(30000, 39999)
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)):
                return port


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
        up = s.compose("up", "-d", "--wait", check=False)
        assert up.returncode == 0, up.stderr[-3000:]
        yield s
    finally:
        s.compose("down", "-v", check=False)


def test_health_through_web(stack):
    assert httpx.get(f"http://127.0.0.1:{stack.port}/api/health").json()["instance_id"] == stack.instance_id


def test_health_reports_version_baked_in_image(stack):
    assert httpx.get(f"http://127.0.0.1:{stack.port}/api/health").json()["bundle_version"] == "test"


def test_backup_script_comes_from_the_image(stack):
    """Server của Coolify không có thư mục nguồn để gắn vào."""
    cid = stack.compose("ps", "-q", "backup").stdout.strip()
    mounts = subprocess.run(["docker", "inspect", "-f", "{{range .Mounts}}{{.Type}} {{end}}", cid],
                            capture_output=True, text=True, check=True).stdout
    assert "bind" not in mounts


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


def test_page_opens_without_the_api(stack):
    """Kết quả sao lưu và khôi phục đọc qua web: api hỏng thì web vẫn phải lên, nếu không sẽ không khôi phục được."""
    try:
        stack.compose("rm", "-sf", "api", "migrate", "web")
        assert stack.compose("up", "-d", "--wait", "web", check=False).returncode == 0
        assert stack.compose("ps", "-q", "api").stdout.strip() == ""
        assert httpx.get(f"http://127.0.0.1:{stack.port}/").status_code == 200
    finally:
        stack.compose("up", "-d", "--wait")


def test_only_named_volumes(stack):
    """Volume không tên bị bỏ lại mỗi lần gỡ bản chạy mà giữ dữ liệu."""
    mounted = set()
    for service in ("db", "api", "web", "backup"):
        cid = stack.compose("ps", "-q", service).stdout.strip()
        mounted |= set(subprocess.run(
            ["docker", "inspect", "-f", '{{range .Mounts}}{{if eq .Type "volume"}}{{.Name}} {{end}}{{end}}', cid],
            capture_output=True, text=True, check=True).stdout.split())
    assert mounted == {f"{stack.project}_{v}" for v in ("pgdata", "backups", "results", "secrets")}


def health(stack) -> dict:
    return httpx.get(f"http://127.0.0.1:{stack.port}/api/health", timeout=8).json()


def wait_engine(stack, want: str, seconds: float = 60) -> None:
    deadline = time.monotonic() + seconds
    while (got := health(stack)["engine"]) != want:
        assert time.monotonic() < deadline, f"bộ máy vẫn {got}: {stack.compose('logs', '--tail', '15', 'worker', 'temporal').stdout[-2500:]}"
        time.sleep(1)


def test_engine_comes_up(stack):
    wait_engine(stack, "ok")


def test_temporal_lives_in_the_app_database(stack):
    """Một bản sao lưu phải chứa cả hồ sơ lẫn luồng của nó."""
    ask = lambda q: stack.compose("exec", "-T", "db", "psql", "-U", "app", "-d", "app", "-tAc", q).stdout.split()
    assert set(ask("SELECT datname FROM pg_database WHERE NOT datistemplate")) == {"app", "postgres"}
    assert set(ask("SELECT schemaname FROM pg_tables WHERE tablename IN ('executions', 'executions_visibility')")) == {"temporal", "temporal_visibility"}


def test_migrate_again_does_not_wait_for_the_running_engine(stack):
    """Lúc nâng cấp, migrate của bản mới chạy khi Temporal cũ còn đang ghi: không được đòi khóa bảng của nó."""
    hold = subprocess.Popen(
        ["docker", "exec", "-i", stack.compose("ps", "-q", "db").stdout.strip(), "psql", "-U", "app", "-d", "app", "-qtA"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        hold.stdin.write("BEGIN; SELECT count(*) >= 0 FROM temporal.executions;\n")
        hold.stdin.flush()
        assert hold.stdout.readline().strip() == "t"
        r = stack.compose("run", "--rm", "--no-deps", "-e", "PGOPTIONS=-c lock_timeout=2000", "migrate", check=False)
        assert r.returncode == 0, r.stderr[-1500:]
    finally:
        hold.stdin.close()
        hold.wait(10)


def test_only_the_web_is_published(stack):
    rows = stack.compose("ps", "-a", "--format", "{{.Service}} {{.Ports}}").stdout.splitlines()
    assert len(rows) >= 8 and [r.split()[0] for r in rows if "->" in r] == ["web"]


def test_broken_engine_does_not_take_the_page_down(stack):
    wait_engine(stack, "ok")
    try:
        stack.compose("stop", "-t", "2", "temporal")
        wait_engine(stack, "down")
        assert health(stack)["status"] == "ok"
    finally:
        stack.compose("up", "-d", "--wait")
    wait_engine(stack, "ok")


TAKES_WORK = """
import asyncio, datetime
from engine.desk import TASK_QUEUE
from temporalio.api.enums.v1 import TaskQueueType
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest
from temporalio.client import Client

async def main():
    c = await Client.connect("temporal:7233")
    await c.workflow_service.describe_task_queue(DescribeTaskQueueRequest(
        namespace="default", task_queue=TaskQueue(name=TASK_QUEUE), task_queue_type=TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW),
        timeout=datetime.timedelta(seconds=3))
asyncio.run(main())
"""


def test_engine_works_soon_after_moving_to_a_new_address(stack):
    """Temporal ghi địa chỉ của nó vào CSDL. Dựng lại mà địa chỉ đổi thì không được mất cả phút đi tìm địa chỉ cũ."""
    def temporal_ip() -> str:
        cid = stack.compose("ps", "-q", "temporal").stdout.strip()
        return subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", cid],
                              capture_output=True, text=True, check=True).stdout.strip()

    wait_engine(stack, "ok")
    old, squatters = temporal_ip(), [f"{stack.project}-chan{i}" for i in range(2)]
    try:
        stack.compose("rm", "-sf", "worker", "temporal")
        stack.compose("exec", "-T", "db", "psql", "-U", "app", "-d", "app", "-c", "DELETE FROM runtime.worker_beat")
        for name in squatters:
            subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "--network", f"{stack.project}_default",
                            "postgres:17-alpine", "sleep", "120"], capture_output=True, check=True)
        stack.compose("up", "-d", "--wait")
        assert temporal_ip() != old
        wait_engine(stack, "ok", seconds=20)
        works = stack.compose("exec", "-T", "worker", "python", "-c", TAKES_WORK, check=False)
        assert works.returncode == 0, works.stderr[-500:]  # báo "ok" thì phải giao được việc thật
    finally:
        subprocess.run(["docker", "rm", "-fv", *squatters], capture_output=True)
