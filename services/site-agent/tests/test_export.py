"""Xuất rồi dựng lại, với Docker giả: nội dung đi đúng chỗ, file mã hóa thật."""
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from deploy_driver.base import DriverError, InstanceSpec

from site_agent import export as module
from site_agent.driver import SiteCompose, spec_from, write
from site_agent.export import Daily, export, new_recovery_key, rebuild

PROJECT = "biz-duc-anh-live"
COMPOSE = (Path(__file__).resolve().parents[3] / "bundle/compose.yaml").read_text(encoding="utf-8")
SPEC = InstanceSpec(PROJECT, "i", "Đức Anh", None, "0.19.0", ("k",), "agentic")
PASSWORD = "m" * 43


class Machine(SiteCompose):
    """Một server: những file nằm trong các container."""

    def __init__(self, folder):
        super().__init__(folder, "agentic")
        self.inside: dict[str, bytes] = {}
        self.calls: list[str] = []

    def create(self, spec, beat=lambda: None, compose=None):
        folder = self._project_dir(spec.project)
        if compose:
            write(folder / "compose.yaml", compose)
        write(folder / "spec.json", json.dumps({**vars(spec)}))
        self._write_env(spec)
        self.calls.append("create")

    def status(self, project):
        return "running"

    def backup(self, project, label, beat=lambda: None, keep=None):
        return f"20270102T010203Z-{label}.sql.gz"

    def restore(self, project, name, beat=lambda: None):
        self.calls.append(f"restore {name}")

    def pipe(self, project, args, *, into=None, out=None):
        where = args[-1] if "tar" not in args else args[args.index("-C") + 1]
        if out:
            out.write(self.inside[where])
        else:
            self.inside[where] = into.read()


@pytest.fixture
def old(tmp_path):
    m = Machine(tmp_path / "cu")
    write(m._env_path(PROJECT), f'DB_PASSWORD="{PASSWORD}"\n')
    m.create(SPEC, compose=COMPOSE)
    m.inside = {"/backups/20270102T010203Z-day-du.sql.gz": b"du-lieu", "/secrets": b"khoa-ban-chay", "/ai-secrets": b"khoa-ai"}
    return m


@pytest.fixture
def out(tmp_path):
    (tmp_path / "nas").mkdir()
    return tmp_path / "nas"


def test_rebuilt_on_another_machine(old, out, tmp_path):
    key, recipient = new_recovery_key()
    file = export(old, PROJECT, recipient, out)
    raw = file.read_bytes()
    assert not any(secret in raw for secret in (b"du-lieu", b"khoa-ban-chay", PASSWORD.encode()))
    assert sorted(p.name for p in old.bundle_dir.iterdir()) == ["instances"]  # không để lại bản chưa mã hóa

    new = Machine(tmp_path / "moi")
    new.bundle_dir.mkdir(exist_ok=True)
    rebuild(new, file, key + "\n", say=lambda _: None)
    assert new.inside == {"cat > /backups/20270102T010203Z-day-du.sql.gz": b"du-lieu", "/secrets": b"khoa-ban-chay", "/ai-secrets": b"khoa-ai"}
    assert new.calls == ["create", "restore 20270102T010203Z-day-du.sql.gz", "create"]
    assert new._read_env(PROJECT)["DB_PASSWORD"] == PASSWORD and new.spec(PROJECT) == SPEC

    with pytest.raises(DriverError, match="đã có"):
        rebuild(new, file, key, say=lambda _: None)


@pytest.mark.parametrize("key, said", [("lung tung", "không đúng dạng"), (None, "sai khóa")], ids=["sai dạng", "khóa khác"])
def test_wrong_recovery_key(old, out, tmp_path, key, said):
    file = export(old, PROJECT, new_recovery_key()[1], out)
    new = Machine(tmp_path / "moi")
    new.bundle_dir.mkdir(exist_ok=True)
    with pytest.raises(DriverError, match=said):
        rebuild(new, file, key or new_recovery_key()[0])
    assert new.projects() == []


def test_forged_file_cannot_smuggle_a_bundle(old, out, tmp_path):
    """Khóa công khai không phải bí mật, nên file mở được chưa chắc là của mình."""
    write(old._project_dir(PROJECT) / "compose.yaml", COMPOSE)
    key, recipient = new_recovery_key()
    bad = COMPOSE.replace("  api:\n", "  api:\n    privileged: true\n", 1)
    old.compose_text = lambda project: bad
    with pytest.MonkeyPatch.context() as m:
        m.setattr(module.guard, "check_compose", lambda text: {"services": {}})
        file = export(old, PROJECT, recipient, out)
    new = Machine(tmp_path / "moi")
    new.bundle_dir.mkdir(exist_ok=True)
    with pytest.raises(DriverError, match="privileged"):
        rebuild(new, file, key)
    assert new.projects() == []


def test_keeps_seven_and_only_its_own(old, out):
    recipient = new_recovery_key()[1]
    for day in range(1, 10):
        (out / f"{PROJECT}-202601{day:02}T000000Z.age").write_text("x")
    (out / "anh-cua-khach.jpg").write_text("x")
    (out / "biz-khac-live-20200101T000000Z.age").write_text("x")
    export(old, PROJECT, recipient, out)
    names = {p.name for p in out.iterdir()}
    assert len([n for n in names if n.startswith(PROJECT)]) == 7
    assert {"anh-cua-khach.jpg", "biz-khac-live-20200101T000000Z.age"} <= names


def test_daily_runs_once_a_day_and_retries_after_a_failure(old, out, tmp_path, monkeypatch):
    daily = Daily(tmp_path, old, new_recovery_key()[1], out)
    daily.once()
    daily.once()
    assert len(list(out.iterdir())) == 1 and daily.state()["problem"] is None
    now = datetime.now(UTC)
    assert not daily.due(now + timedelta(hours=23)) and daily.due(now + timedelta(hours=25))

    def full(*_):
        raise OSError("No space left on device")

    monkeypatch.setattr(module, "export", full)
    write(tmp_path / module.STATE, json.dumps({**daily.state(), "tried_at": (now - timedelta(days=2)).isoformat()}))
    daily.once()
    state = daily.state()
    assert "No space" in state["problem"] and state["exported_at"] and daily.due(now + timedelta(hours=2))


def test_old_spec_file_is_readable():
    assert spec_from(json.loads(json.dumps({**vars(SPEC)}))) == SPEC


def test_a_source_inside_the_customers_network_is_allowed(tmp_path):
    """Phần mềm nguồn của khách thường nằm ngay trong mạng công ty. Trên server dùng chung thì vẫn bị chặn."""
    import yaml

    assert SiteCompose(tmp_path, "agentic")._own_values(SPEC) == {"ALLOW_PRIVATE_SOURCES": "1"}
    services = yaml.safe_load(COMPOSE)["services"]
    asking = {name for name, s in services.items() if "ALLOW_PRIVATE_SOURCES" in (s.get("environment") or {})}
    assert asking == {"api", "worker"}  # hai nơi gọi phần mềm nguồn
    assert services["api"]["environment"]["ALLOW_PRIVATE_SOURCES"] == "${ALLOW_PRIVATE_SOURCES:-}"
