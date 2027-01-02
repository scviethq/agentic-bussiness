import dataclasses
import importlib.util
import json
import os
import random
import re
import shlex
import socket
import stat
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from deploy_driver.base import DriverError, InstanceSpec, compose_for
from deploy_driver.local_compose import COMPOSE_VARIABLES, LocalComposeDriver, env_quote

from .driver_contract import DriverContract

REPO = Path(__file__).resolve().parents[2]
BUNDLE = REPO / "bundle"


def free_port() -> int:
    """Ngoài khoảng hệ điều hành tự cấp, để tiến trình khác không vô tình lấy mất trước khi Docker kịp dùng."""
    while True:
        port = random.randint(30000, 39999)
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)):
                return port


def make_spec(**kw) -> InstanceSpec:
    hexid = uuid.uuid4().hex[:8]
    base = dict(project=f"biz-t{hexid}-test", instance_id=str(uuid.uuid4()), business_name="Công ty Thử",
                port=free_port(), bundle_version="test", release_public_keys=("khoa-cu",))
    base.update(kw)
    return InstanceSpec(**base)


def read_env(driver, spec) -> dict:
    out = {}
    for line in (driver.runtime_dir / spec.project / ".env").read_text(encoding="utf-8").splitlines():
        k, _, v = line.partition("=")
        out[k] = v
    return out


def containers(project: str, service: str) -> list[str]:
    return subprocess.run(
        ["docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={project}",
         "--filter", f"label=com.docker.compose.service={service}"],
        capture_output=True, text=True, check=True).stdout.split()


def psql(project: str, sql: str) -> str:
    (cid,) = containers(project, "db")
    return subprocess.run(["docker", "exec", cid, "psql", "-U", "app", "-d", "app", "-tAc", sql],
                          capture_output=True, text=True, check=True).stdout.strip()


def api_container_env(project: str) -> dict:
    (cid,) = containers(project, "api")
    env = json.loads(subprocess.run(["docker", "inspect", "-f", "{{json .Config.Env}}", cid],
                                    capture_output=True, text=True, check=True).stdout)
    return dict(e.split("=", 1) for e in env)


@pytest.fixture
def driver(tmp_path):
    return LocalComposeDriver(bundle_dir=BUNDLE, runtime_dir=tmp_path / "instances")


@pytest.fixture
def spec(driver):
    s = make_spec()
    yield s
    driver.destroy(s.project, remove_data=True)


class LocalProbe:
    def __init__(self, spec):
        self.spec, self.url = spec, f"http://127.0.0.1:{spec.port}"

    def sql(self, query: str) -> str:
        return psql(self.spec.project, query)

    def backup_sh(self, script: str) -> str:
        (cid,) = containers(self.spec.project, "backup")
        return subprocess.run(["docker", "exec", cid, "sh", "-c", script], capture_output=True, text=True,
                              check=True).stdout

    def health(self) -> dict:
        return httpx.get(f"{self.url}/api/health", timeout=10).json()


@pytest.fixture
def probe(spec):
    return LocalProbe(spec)


@pytest.fixture(scope="session")
def newer() -> str:
    spec = importlib.util.spec_from_file_location("broken_images", BUNDLE / "tests/broken_images.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.build(tags=["next"])
    return "next"


@pytest.fixture(scope="session")
def engineless() -> str:
    version = "0.0.1"  # số nhỏ hơn 0.3.0 nên dùng compose của 0.3.0
    subprocess.run(["docker", "build", "-q", "-t", f"agentic/instance-api:{version}", "-"], check=True, text=True,
                   input=f"FROM agentic/instance-api:test\nENV BUNDLE_VERSION={version}\n", capture_output=True)
    for name in ("web", "backup"):
        subprocess.run(["docker", "tag", f"agentic/instance-{name}:test", f"agentic/instance-{name}:{version}"], check=True)
    return version


@pytest.mark.docker
class TestContract(DriverContract):
    pass


class SlowDriver(LocalComposeDriver):
    """Thay lệnh docker bằng một lệnh shell ghi lại lúc bắt đầu, lúc kết thúc."""

    def __init__(self, *a, seconds: float, log: Path, **kw):
        super().__init__(*a, **kw)
        self.seconds, self.log = seconds, log

    def _check_images(self, spec):
        pass

    def _up_command(self, spec, env_path):
        return ["sh", "-c", f'echo "start $$" >> {self.log}; sleep {self.seconds}; echo "end $$" >> {self.log}']


@pytest.fixture
def driver_with_slow_command(tmp_path):
    return SlowDriver(bundle_dir=BUNDLE, runtime_dir=tmp_path / "instances", seconds=3, log=tmp_path / "log")


# ---- không cần Docker ----

class ConfigDriver(LocalComposeDriver):
    """Compose thật, nhưng chỉ in ra các image nó sẽ dùng."""

    def _check_images(self, spec):
        pass

    def _up_command(self, spec, env_path):
        return ["sh", "-c", f"{shlex.join(self._compose(spec.project, env_path))} config --images "
                            f"> {self.runtime_dir / 'images'}"]


def test_worker_environment_does_not_override_the_instance(tmp_path, monkeypatch):
    """Compose ưu tiên biến môi trường hơn .env. Worker có BUNDLE_VERSION riêng: không được lọt vào bản chạy."""
    for name in ("BUNDLE_VERSION", "IMAGE_PREFIX", "DB_PASSWORD", "WEB_PORT", "COMPOSE_FILE"):
        monkeypatch.setenv(name, "cua-worker")
    d = ConfigDriver(bundle_dir=BUNDLE, runtime_dir=tmp_path)
    d.create(make_spec(bundle_version="0.2.0"))
    images = (tmp_path / "images").read_text().split()
    assert "agentic/instance-api:0.2.0" in images and "cua-worker" not in " ".join(images)


@pytest.mark.parametrize("version, file", [
    ("0.2.0", "older/0.3.0.yaml"), ("0.3", "older/0.3.0.yaml"), ("0.3.0", "older/0.3.0.yaml"), ("0.3.1", "older/0.4.0.yaml"),
    ("0.4.0", "older/0.4.0.yaml"), ("0.5.0", "older/0.5.0.yaml"), ("0.6.0", "older/0.8.1.yaml"), ("0.8.1", "older/0.8.1.yaml"), ("0.9.0", "older/0.9.0.yaml"), ("0.10.0", "older/0.18.0.yaml"), ("0.18.0", "older/0.18.0.yaml"), ("0.19.0", "compose.yaml"), ("test", "compose.yaml")])
def test_compose_for(version, file):
    assert compose_for(BUNDLE, version) == BUNDLE / file


def released_versions() -> list[str]:
    tags = subprocess.run(["git", "tag", "--list", "v[0-9]*"], cwd=REPO, capture_output=True, text=True).stdout.split()
    return [t.removeprefix("v") for t in tags]


@pytest.mark.parametrize("version", released_versions())
def test_a_released_version_keeps_the_compose_it_shipped_with(version):
    """Sửa compose.yaml sau khi phát hành thì phải chép bản cũ vào bundle/older/<phiên bản>.yaml trước."""
    shipped = subprocess.run(["git", "show", f"v{version}:bundle/compose.yaml"], cwd=REPO, capture_output=True, text=True)
    assert compose_for(BUNDLE, version).read_text(encoding="utf-8") == shipped.stdout


def test_every_command_uses_the_compose_of_the_running_version(driver_with_slow_command):
    d = driver_with_slow_command
    d.seconds = 0
    spec = make_spec(bundle_version="0.3.0")
    d.create(spec)
    assert str(BUNDLE / "older/0.3.0.yaml") in d._compose(spec.project, d._env_path(spec.project))
    d.create(replace(spec, bundle_version="0.19.0"))
    assert str(BUNDLE / "compose.yaml") in d._compose(spec.project, d._env_path(spec.project))


def test_command_survives_ctrl_c_on_the_worker(driver_with_slow_command):
    """Đóng cửa sổ worker giữa chừng: lệnh docker phải chạy nốt và giữ khóa, không để lần sau chen vào."""
    d = driver_with_slow_command
    d._up_command = lambda spec, env_path: ["sh", "-c", f"ps -o pgid= -p $$ > {d.log}"]
    d.create(make_spec())
    assert int(d.log.read_text()) != os.getpgrp()


def test_every_compose_variable_is_shielded():
    text = "".join((BUNDLE / f).read_text(encoding="utf-8") for f in ("compose.yaml", "compose.local.yaml"))
    used = {v for v in re.findall(r"\$\{([A-Z_]+)", text) if not v.startswith("COMPOSE_")}
    assert used and used <= COMPOSE_VARIABLES


def test_env_file_written_with_private_mode_and_all_vars(driver_with_slow_command):
    d = driver_with_slow_command
    d.seconds = 0
    spec = make_spec(business_name='Xưởng #1 "A" $5')
    d.create(spec)
    env_path = d.runtime_dir / spec.project / ".env"
    assert stat.S_IMODE(env_path.stat().st_mode) == 0o600
    env = read_env(d, spec)
    assert set(env) == {"INSTANCE_ID", "BUSINESS_NAME", "DB_PASSWORD", "RELEASE_PUBLIC_KEYS", "IMAGE_PREFIX",
                        "BUNDLE_VERSION", "WEB_PORT", "DEPLOY_ID"}
    assert env["INSTANCE_ID"] == env_quote(spec.instance_id) and env["WEB_PORT"] == env_quote(str(spec.port))
    assert len(env["DB_PASSWORD"]) >= 40


def test_create_keeps_password_and_refreshes_other_vars(driver_with_slow_command):
    d = driver_with_slow_command
    d.seconds = 0
    spec = make_spec()
    d.create(spec)
    pw, deploy = read_env(d, spec)["DB_PASSWORD"], read_env(d, spec)["DEPLOY_ID"]
    d.create(replace(spec, release_public_keys=("khoa-cu", "khoa-moi"), bundle_version="0.2.0"))
    env = read_env(d, spec)
    assert env["DB_PASSWORD"] == pw and env["DEPLOY_ID"] != deploy  # mã mới thì Temporal và worker khởi động lại
    assert env["RELEASE_PUBLIC_KEYS"] == env_quote("khoa-cu,khoa-moi") and env["BUNDLE_VERSION"] == env_quote("0.2.0")
    assert not list((d.runtime_dir / spec.project).glob("*.tmp"))


def test_beat_called_while_waiting(driver_with_slow_command):
    beats = []
    driver_with_slow_command.create(make_spec(), beat=lambda: beats.append(time.monotonic()))
    assert len(beats) >= 2


def test_second_create_waits_for_lock(driver_with_slow_command):  # Điểm soát 12
    d = driver_with_slow_command
    spec = make_spec()
    beats = []
    threads = [threading.Thread(target=d.create, args=(spec,), kwargs={"beat": lambda: beats.append(1)})
               for _ in range(2)]
    for t in threads:
        t.start()
        time.sleep(0.3)
    for t in threads:
        t.join(timeout=20)
    words = [w for w in d.log.read_text().split() if not w.isdigit()]
    assert words == ["start", "end", "start", "end"]
    assert len(beats) >= 4


def test_lock_survives_worker_killed_mid_command(driver_with_slow_command, tmp_path):
    """Worker bị SIGKILL giữa chừng: lệnh con vẫn giữ khóa, lần gọi sau phải đợi lệnh đó xong."""
    d = driver_with_slow_command
    spec = make_spec()
    script = f"""
import dataclasses, json
from pathlib import Path
from deploy_driver.base import InstanceSpec
from deploy_driver.local_compose import LocalComposeDriver

class Orphan(LocalComposeDriver):
    def _check_images(self, spec):
        pass

    def _up_command(self, spec, env_path):
        return ["sh", "-c", "echo orphan-start >> {d.log}; sleep 3; echo orphan-end >> {d.log}"]

spec = InstanceSpec(**json.loads({json.dumps(json.dumps(dataclasses.asdict(spec)))!s}))
spec = dataclasses.replace(spec, release_public_keys=tuple(spec.release_public_keys))
Orphan(bundle_dir=Path({str(BUNDLE)!r}), runtime_dir=Path({str(d.runtime_dir)!r})).create(spec)
"""
    worker = subprocess.Popen([sys.executable, "-c", script])
    deadline = time.monotonic() + 10
    while not (d.log.exists() and "orphan-start" in d.log.read_text()):
        assert time.monotonic() < deadline and worker.poll() is None
        time.sleep(0.1)
    worker.kill()
    worker.wait()
    d.seconds = 0
    d.create(spec)
    words = [w for w in d.log.read_text().split() if not w.isdigit()]
    assert words == ["orphan-start", "orphan-end", "start", "end"]


def test_failed_command_raises_driver_error_with_stderr_tail(tmp_path):
    class Failing(LocalComposeDriver):
        def _check_images(self, spec):
            pass

        def _up_command(self, spec, env_path):
            return ["sh", "-c", "echo bat-dau >&2; printf 'x%.0s' $(seq 1 600) >&2; echo ' LOI-CUOI' >&2; exit 3"]

    with pytest.raises(DriverError) as e:
        Failing(bundle_dir=BUNDLE, runtime_dir=tmp_path / "i").create(make_spec())
    assert e.value.reason.endswith("LOI-CUOI") and len(e.value.reason) <= 500 and "bat-dau" not in e.value.reason


def test_docker_down_is_not_reported_as_missing_image(driver, monkeypatch):
    monkeypatch.setenv("DOCKER_HOST", "unix:///khong/co/docker.sock")
    with pytest.raises(DriverError) as e:
        driver.create(make_spec())
    assert "daemon" in e.value.reason and "build.sh" not in e.value.reason


# ---- cần Docker ----

def started_at(project: str, service: str) -> str:
    (cid,) = containers(project, service)
    return subprocess.run(["docker", "inspect", "-f", "{{.State.Status}} {{.State.StartedAt}}", cid],
                          capture_output=True, text=True, check=True).stdout


@pytest.mark.docker
def test_missing_image_leaves_running_instance_alone(driver, spec):  # Điểm soát 2 (lát 0b)
    driver.create(spec)
    before = started_at(spec.project, "api")
    env_before = read_env(driver, spec)
    with pytest.raises(DriverError, match="bundle/build.sh khong-co"):
        driver.create(replace(spec, bundle_version="khong-co"))
    assert started_at(spec.project, "api") == before and before.startswith("running")
    assert read_env(driver, spec) == env_before


@pytest.mark.docker
def test_env_quote_roundtrips_through_compose(tmp_path):
    value = 'Xưởng #1 "A" O\'Hara $5 \\x'
    (tmp_path / "c.yaml").write_text("services:\n  x:\n    image: busybox\n    environment:\n      N: ${N}\n")
    (tmp_path / "e.env").write_text(f"N={env_quote(value)}\n", encoding="utf-8")
    out = subprocess.run(["docker", "compose", "-f", str(tmp_path / "c.yaml"), "--env-file", str(tmp_path / "e.env"),
                          "config", "--format", "json"], capture_output=True, text=True, check=True).stdout
    assert json.loads(out)["services"]["x"]["environment"]["N"].replace("$$", "$") == value


@pytest.mark.docker
def test_create_twice_keeps_secret_and_one_db(driver, spec):
    driver.create(spec)
    pw1 = read_env(driver, spec)["DB_PASSWORD"]
    driver.create(spec)
    assert read_env(driver, spec)["DB_PASSWORD"] == pw1
    assert len(containers(spec.project, "db")) == 1 and driver.status(spec.project) == "running"


@pytest.mark.docker
def test_compose_failure_raises_driver_error(driver):
    bad = make_spec(bundle_version="không hợp lệ")
    try:
        with pytest.raises(DriverError) as e:
            driver.create(bad)
        assert e.value.reason.strip()
    finally:
        driver.destroy(bad.project, remove_data=True)


@pytest.mark.docker
def test_destroy_keep_data_then_create_again(driver, spec):  # Điểm soát 10
    driver.create(spec)
    psql(spec.project, "CREATE TABLE giu_lai (x text); INSERT INTO giu_lai VALUES ('còn đây')")
    driver.destroy(spec.project, remove_data=False)
    assert driver.status(spec.project) == "missing" and (driver.runtime_dir / spec.project / ".env").exists()
    driver.create(spec)
    assert psql(spec.project, "SELECT x FROM giu_lai") == "còn đây" and driver.status(spec.project) == "running"


@pytest.mark.docker
def test_new_public_key_reaches_existing_instance(driver, spec):  # Điểm soát 11
    driver.create(spec)
    pw = read_env(driver, spec)["DB_PASSWORD"]
    driver.create(replace(spec, release_public_keys=(*spec.release_public_keys, "khoa-moi")))
    assert "khoa-moi" in api_container_env(spec.project)["RELEASE_PUBLIC_KEYS"]
    assert read_env(driver, spec)["DB_PASSWORD"] == pw


@pytest.mark.docker
def test_blocked_port_is_not_reported_as_ours(driver, spec):  # Điểm soát 9
    """Port bị chiếm: dựng lỗi, và port đó không tính là của bản chạy. Đổi port thì dựng được."""
    with socket.socket() as other:
        other.bind(("127.0.0.1", spec.port))
        other.listen()
        with pytest.raises(DriverError):
            driver.create(spec)
        assert not driver.holds_port(spec.project, spec.port)
    moved = replace(spec, port=free_port())
    driver.create(moved)
    assert driver.holds_port(spec.project, moved.port) and not driver.holds_port(spec.project, spec.port)


@pytest.mark.docker
def test_destroy_then_status_missing(driver, spec):
    driver.create(spec)
    driver.destroy(spec.project, remove_data=True)
    assert driver.status(spec.project) == "missing" and not (driver.runtime_dir / spec.project).exists()


@pytest.mark.docker
def test_status_missing_for_unknown_project(driver):
    assert driver.status(f"biz-khong-co-{uuid.uuid4().hex[:6]}-test") == "missing"


@pytest.mark.docker
def test_web_serves_command_result_by_its_secret_name(driver, spec, probe):
    driver.create(spec)
    name = "0123456789abcdef" * 4
    probe.backup_sh(f"result.sh {name} backup.sh list")
    base = f"http://127.0.0.1:{spec.port}/internal/results/"
    found = httpx.get(base + name)
    assert found.status_code == 200 and found.text.splitlines()[0] == "0"
    assert httpx.get(base + "f" * 64).status_code == 404
    for path in ("", ".", name[:-1], "../etc/passwd", "."+name):
        assert httpx.get(base + path).text.splitlines()[:1] != ["0"]
    assert httpx.get(base).status_code != 200 or name not in httpx.get(base).text
