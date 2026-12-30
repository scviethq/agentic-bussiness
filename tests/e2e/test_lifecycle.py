"""Các thao tác trên bản chạy thật. Mỗi test một nhóm, chạy song song được với -n 5 --dist loadgroup."""
import importlib.util
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa

from .harness import (
    REPO,
    container,
    create_and_publish,
    docker,
    health,
    press,
    project,
    psql,
    wait_idle,
    wait_until,
)

pytestmark = pytest.mark.e2e


@pytest.fixture(scope="session")
def next_images():
    spec = importlib.util.spec_from_file_location("broken_images", REPO / "bundle/tests/broken_images.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.build()


def running(control, name: str) -> str:
    slug = create_and_publish(control, name)
    inst = wait_idle(control, slug)
    assert inst["status"] == "running", inst["status_reason"]
    return slug


def pause_the_rest(control) -> None:
    """Nâng cả nhóm lấy mọi bản đang chạy, kể cả bản do bài khác trên cùng luồng để lại."""
    for b in control.http.get("/businesses").json():
        if (b["instance"] or {}).get("status") == "running":
            press(control, b["slug"], "pause")
            wait_idle(control, b["slug"])


def started_at(slug: str) -> dict[str, str]:
    return {s: docker("inspect", "-f", "{{.State.StartedAt}}", container(project(slug), s))
            for s in ("db", "api", "web", "backup")}


def migration(slug: str) -> str:
    return psql(project(slug), "SELECT version_num FROM public.alembic_version")


@pytest.mark.xdist_group("e2e-upgrade")
def test_broken_upgrade_rolls_back_and_neighbour_untouched(control, worker, next_images):  # Điểm soát 1
    pause_the_rest(control)
    a, b = create_and_publish(control, "up-a"), create_and_publish(control, "up-b")
    assert [wait_idle(control, s)["status"] for s in (a, b)] == ["running", "running"]
    psql(project(a), "CREATE TABLE don_hang (x int); INSERT INTO don_hang VALUES (7)")
    before = started_at(b)

    for version in ("next-broken", "next-old-schema", "next-replaced"):
        control.ship(version)
        press(control, a, "upgrade")
        inst = wait_idle(control, a)
        assert (inst["status"], inst["bundle_version"]) == ("running", "test"), inst["status_reason"]
        assert f"Nâng lên {version} không được, đã lùi về test" in inst["status_reason"]
        h = health(inst["url"])
        assert (h["bundle_version"], h["release_version"]) == ("test", 1)
        assert migration(a) == "9999_next"  # CSDL đã bị bản mới đổi, bản cũ vẫn chạy
        assert psql(project(a), "SELECT x FROM don_hang") == "7"

    # Cả nhóm: bản tốt thì lên hết, lần lượt.
    control.ship("next")
    assert control.http.post("/upgrades").json() == {"target": "next", "slugs": [a, b]}
    assert started_at(b) == before
    wait_until(lambda: all(control.http.get(f"/businesses/{s}").json()["instance"]["bundle_version"] == "next"
                           for s in (a, b)), timeout=200)
    for s in (a, b):
        inst = wait_idle(control, s)
        assert (inst["status"], inst["status_reason"]) == ("running", None)
        assert health(inst["url"])["bundle_version"] == "next"
    assert psql(project(a), "SELECT x FROM don_hang") == "7"


@pytest.mark.xdist_group("e2e-dead-worker")
def test_upgrade_with_a_dead_worker_rolls_back(control, worker, next_images):
    """Trang trả lời bình thường nhưng không ai chạy luồng: vẫn là nâng cấp hỏng."""
    slug = running(control, "no-worker")
    control.ship("next-no-worker")
    press(control, slug, "upgrade")
    # Compose chờ worker "running": có lúc bắt gặp nó ngay giữa hai lần chết, có lúc phải chờ gần 3 phút.
    inst = wait_idle(control, slug, timeout=420)
    assert (inst["status"], inst["bundle_version"]) == ("running", "test"), inst["status_reason"]
    assert "đã lùi về test" in inst["status_reason"]
    assert health(inst["url"])["engine"] == "ok"


@pytest.mark.xdist_group("e2e-worker")
def test_worker_killed_mid_upgrade_finishes(control, worker, next_images):  # Điểm soát 5
    slug = running(control, "up-kill")
    control.ship("next")
    press(control, slug, "upgrade")
    api = container(project(slug), "api")
    wait_until(lambda: api not in docker("ps", "-aq", "--no-trunc", "--filter",
                                         f"label=com.docker.compose.project={project(slug)}")
               and api not in docker("ps", "-aq"), timeout=120, every=0.1)
    worker.kill()
    worker.restart()
    inst = wait_idle(control, slug)
    assert (inst["status"], inst["bundle_version"]) in (("running", "next"), ("running", "test"))
    assert health(inst["url"])["bundle_version"] == inst["bundle_version"]
    container(project(slug), "api")  # đúng một container


@pytest.mark.xdist_group("e2e-pause")
def test_pause_then_resume(control, worker):
    slug = running(control, "pause")
    url = wait_idle(control, slug)["url"]
    psql(project(slug), "CREATE TABLE don_hang (x int); INSERT INTO don_hang VALUES (7)")
    press(control, slug, "pause")
    assert wait_idle(control, slug)["status"] == "paused"
    with pytest.raises(httpx.HTTPError):
        health(url)
    press(control, slug, "resume")
    inst = wait_idle(control, slug)
    assert inst["status"] == "running" and health(inst["url"])["release_version"] == 1
    assert psql(project(slug), "SELECT x FROM don_hang") == "7"


@pytest.mark.xdist_group("e2e-remove")
def test_removed_then_rebuilt_then_purged(control, worker, env):  # Điểm soát 8
    slug = running(control, "remove")
    name, confirm = project(slug), {"confirm_name": f"Công ty {slug}"}
    psql(name, "CREATE TABLE don_hang (x int); INSERT INTO don_hang VALUES (7)")
    by_label = ("--filter", f"label=com.docker.compose.project={name}")

    press(control, slug, "remove", **confirm)
    assert wait_idle(control, slug)["status"] == "removed"
    assert docker("ps", "-aq", *by_label) == ""
    assert set(docker("volume", "ls", "-q", *by_label).split()) == {f"{name}_{v}" for v in ("pgdata", "backups", "results", "secrets", "ai-secrets")}

    press(control, slug, "rebuild")
    inst = wait_idle(control, slug)
    assert inst["status"] == "running" and health(inst["url"])["release_version"] == 1
    assert psql(name, "SELECT x FROM don_hang") == "7"

    press(control, slug, "remove", **confirm)
    wait_idle(control, slug)
    assert control.http.post(f"/businesses/{slug}/purge", json=confirm).status_code == 409
    engine = sa.create_engine(env["DATABASE_URL"])
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.instance SET removed_at = now() - interval '31 days'"))
    engine.dispose()
    press(control, slug, "purge", **confirm)
    inst = wait_idle(control, slug)
    assert inst["purged_at"] and inst["status_reason"] is None
    assert docker("volume", "ls", "-q", *by_label) == "" and not Path(env["RUNTIME_DIR"], name).exists()


@pytest.mark.xdist_group("e2e-restore")
def test_restore_from_before_upgrade(control, worker, next_images):  # Điểm soát 9
    slug = running(control, "restore")
    name = project(slug)
    psql(name, "CREATE TABLE don_hang (x int); INSERT INTO don_hang VALUES (7)")
    control.ship("next")
    press(control, slug, "upgrade")
    assert wait_idle(control, slug)["bundle_version"] == "next"
    psql(name, "UPDATE don_hang SET x = 8")

    backups = control.http.get(f"/businesses/{slug}/backups").json()
    (before,) = [b for b in backups if b["label"] == "nang-cap"]
    assert before["size"] > 0
    press(control, slug, "restore", backup=before["name"], confirm_name=f"Công ty {slug}")
    inst = wait_idle(control, slug)
    assert (inst["status"], inst["status_reason"]) == ("running", None)
    assert psql(name, "SELECT x FROM don_hang") == "7"
    assert migration(slug) == "9999_next"  # CSDL cũ đã được nâng lại
    h = health(inst["url"])
    assert (h["bundle_version"], h["release_version"], h["status"]) == ("next", 1, "ok")
    labels = [b["label"] for b in control.http.get(f"/businesses/{slug}/backups").json()]
    assert "khoi-phuc" in labels
