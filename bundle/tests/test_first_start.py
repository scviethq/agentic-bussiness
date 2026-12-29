"""Lần đầu PostgreSQL chạy một server tạm chỉ nghe socket nội bộ, rồi tắt đi bật lại. Trong lúc đó phải là "chưa sẵn sàng":
bước migrate và bước dựng bảng của Temporal chỉ chạy một lần, nối trượt là hỏng cả lần dựng.
"""
import subprocess
import time
import uuid
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.docker

REPO = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(("package", "service"), [("bundle/compose.yaml", "db"), ("deploy/studio/compose.yaml", "studio-db")])
def test_database_is_not_ready_while_it_is_being_created(package, service, tmp_path):
    spec = yaml.safe_load((REPO / package).read_text())["services"][service]
    kind, command = spec["healthcheck"]["test"]
    assert kind == "CMD-SHELL"
    slow = tmp_path / "slow.sh"
    slow.write_text("touch /tmp/creating\nsleep 3\n")
    slow.chmod(0o755)
    env = {**spec["environment"], "POSTGRES_PASSWORD": "x"}
    name = f"test-first-start-{uuid.uuid4().hex[:8]}"

    def inside(what: str) -> int:
        return subprocess.run(["docker", "exec", name, "sh", "-c", what], capture_output=True).returncode

    def wait(what: str) -> None:
        deadline = time.monotonic() + 15
        while inside(what) != 0:
            assert time.monotonic() < deadline, what
            time.sleep(0.2)

    subprocess.run(["docker", "run", "-d", "--name", name, "--tmpfs", "/var/lib/postgresql/data",
                    "-v", f"{slow}:/docker-entrypoint-initdb.d/slow.sh:ro",
                    *(x for k, v in env.items() for x in ("-e", f"{k}={v}")), spec["image"]], check=True, capture_output=True)
    try:
        wait("test -e /tmp/creating")
        assert inside(command) != 0
        wait(command)
    finally:
        subprocess.run(["docker", "rm", "-fv", name], capture_output=True)
