"""Hỏi thăm các bản chạy, trang Vận hành, tin báo ra ngoài, và đổi khóa."""
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import sqlalchemy as sa
from deploy_driver.base import BackupInfo, DriverError

from control.models import Watch
from control.provisioning.starter import InstanceRefused
from control.settings import Settings
from control.watch import GONE, WORDS, Problem, Watcher, said

from .test_provision_activities import acts, driver, published, remote  # noqa: F401

ONE = "/api/businesses/duc-anh"


def stamp(hours_ago):
    return f"{datetime.now(UTC) - timedelta(hours=hours_ago):%Y%m%dT%H%M%SZ}"


@pytest.fixture
def instance(published, remote, driver, session, set_running):  # noqa: F811
    """Bản chạy đang yên ổn, tự xét mình được. `problems` là câu trả lời của nó."""
    remote.problems = []
    remote.command = lambda request: httpx.Response(200, json={"problems": remote.problems})
    driver.names = [f"{stamp(1)}-truoc-nang-cap.sql.gz", f"{stamp(20)}.sql.gz"]
    driver.list_backups = lambda project: [BackupInfo(n, 1) for n in driver.names]
    set_running()
    return remote


@pytest.fixture
def set_running(engine):
    def go(hours=30, **columns):
        values = {"status": "running", "operation": None, "url": "http://127.0.0.1:20000"} | columns
        with engine.begin() as c:
            c.execute(sa.text("UPDATE registry.instance SET updated_at = now() - make_interval(hours => :h), created_at = now() - make_interval(hours => :h), "
                              + ", ".join(f"{k} = :{k}" for k in values)), values | {"h": hours})

    return go


class Inbox:
    def __init__(self):
        self.texts, self.down = [], False

    def __call__(self, request):
        if self.down:
            raise httpx.ConnectError("x")
        self.texts.append(json.loads(request.content)["text"])
        return httpx.Response(200)


@pytest.fixture
def inbox():
    return Inbox()


@pytest.fixture
def watcher(acts, session_factory, inbox):  # noqa: F811
    return Watcher(session_factory, acts, "https://tin.example.vn/bi-mat", "https://studio.example.vn", httpx.Client(transport=httpx.MockTransport(inbox)))


@pytest.fixture
def seen(client):
    def go():
        row, = client.get("/api/watch").json()
        return [p["code"] for p in row["problems"]]

    return go


def test_all_quiet(watcher, instance, seen, inbox, client):
    watcher.run_once()
    row, = client.get("/api/watch").json()
    assert (row["problems"], row["partial"], row["late"], inbox.texts) == ([], False, False, [])
    assert instance.received[-1]["payload"]["command"] == "watch.state"


def test_a_problem_is_told_once_and_again_when_gone(watcher, instance, seen, inbox, client):
    instance.problems = [{"code": "runs_stuck", "n": 3}]
    watcher.run_once()
    since = client.get("/api/watch").json()[0]["problems"][0]["since"]
    instance.problems = [{"code": "runs_stuck", "n": 4}]
    watcher.run_once()
    got = client.get("/api/watch").json()[0]["problems"][0]
    assert got["text"].startswith("4 hồ sơ") and got["since"] == since and len(inbox.texts) == 1
    assert "Công ty Đức Anh" in inbox.texts[0] and "3 hồ sơ" in inbox.texts[0] and "https://studio.example.vn/#/van-hanh" in inbox.texts[0]
    instance.problems = []
    watcher.run_once()
    assert seen() == [] and len(inbox.texts) == 2 and "Đã hết: hồ sơ kẹt" in inbox.texts[1]


def test_a_message_that_did_not_go_is_sent_later(watcher, instance, inbox, caplog):
    inbox.down, instance.problems = True, [{"code": "engine_down"}]
    watcher.run_once()
    assert inbox.texts == [] and "bi-mat" not in caplog.text
    inbox.down = False
    watcher.run_once()
    assert len(inbox.texts) == 1


def test_no_answer_three_times(watcher, instance, seen, inbox):
    instance.problems = [{"code": "connection_broken", "systems": ["Odoo"]}]
    watcher.run_once()
    instance.command = lambda request: httpx.Response(502)
    watcher.run_once()
    watcher.run_once()
    assert seen() == ["connection_broken"]
    watcher.run_once()
    assert seen() == ["silent", "connection_broken"]
    assert not any("Đã hết" in t for t in inbox.texts)  # không hỏi được thì không biết đã hết chưa
    instance.command = lambda request: httpx.Response(200, json={"problems": []})
    watcher.run_once()
    assert seen() == [] and "không trả lời" in inbox.texts[-1]


@pytest.mark.parametrize("body", [{}, {"problems": [{"code": 5}]}, {"problems": [{"code": "x" * 50}]}])
def test_nonsense_counts_as_no_answer(watcher, instance, session, body):
    instance.command = lambda request: httpx.Response(200, json=body)
    watcher.run_once()
    assert session.scalars(sa.select(Watch)).one().misses == 1


def test_older_software_is_only_known_to_be_alive(watcher, instance, seen, client):
    instance.command = lambda request: httpx.Response(422, json={"detail": "x"})
    watcher.run_once()
    assert client.get("/api/watch").json()[0]["partial"] is True and seen() == []
    instance.engine = "down"
    watcher.run_once()
    assert seen() == ["engine_down"]


def test_daily_backup(watcher, instance, driver, seen, session, engine):  # noqa: F811
    driver.names = [f"{stamp(1)}-truoc-nang-cap.sql.gz", f"{stamp(27)}.sql.gz"]
    watcher.run_once()
    assert seen() == ["backup_old"]
    driver.names = [f"{stamp(0)}.sql.gz"]
    watcher.run_once()
    assert seen() == ["backup_old"]  # chưa tới lượt hỏi lại
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.watch SET backup_asked_at = now() - interval '31 minutes'"))
    watcher.run_once()
    assert seen() == []


def test_backup_is_not_judged_too_early(watcher, instance, driver, seen, set_running):  # noqa: F811
    driver.names = []
    set_running(hours=0)
    watcher.run_once()
    assert seen() == []


def test_backup_list_unavailable(watcher, instance, driver, seen):  # noqa: F811
    def broken(project):
        raise DriverError("x")

    driver.list_backups = broken
    watcher.run_once()
    assert seen() == []


def test_customer_server(watcher, instance, seen, engine):
    with engine.begin() as c:
        c.execute(sa.text("INSERT INTO registry.server (key, name, driver, country, image_prefix, address, seen_at, agent) VALUES "
                          "('khach', 'x', 'site', 'VN', 'x', 'https://x.vn', now(), CAST(:a AS jsonb))"),
                  {"a": json.dumps({"disk_free_gb": 4.5, "last_export_at": datetime.now(UTC).isoformat(), "export_problem": "Thư mục không ghi được"})})
        c.execute(sa.text("UPDATE registry.instance SET server_key = 'khach'"))
        inst = c.execute(sa.text("SELECT id FROM registry.instance")).scalar_one()
    from sqlalchemy.orm import Session

    from control.models import Instance
    with Session(engine) as s:
        found = watcher._around(s, s.get(Instance, inst), Watch(instance_id=inst), datetime.now(UTC))
    assert [p.code for p in found] == ["export_old", "disk_low"]
    assert said(found[1])[0] == "Ổ đĩa server của khách chỉ còn 4,5 GB."


def test_nothing_is_asked_while_working_or_stopped(watcher, instance, seen, set_running):
    instance.problems = [{"code": "engine_down"}]
    watcher.run_once()
    count = len(instance.received)
    set_running(operation="upgrade", status="upgrading")
    watcher.run_once()
    assert len(instance.received) == count and seen() == ["engine_down"]
    set_running(status="paused")
    watcher.run_once()
    assert len(instance.received) == count and seen() == []


def test_late_when_the_worker_stops(client, instance, set_running):
    set_running(hours=1)
    assert client.get("/api/watch").json()[0]["late"] is True
    set_running(hours=1, status="paused")
    assert client.get("/api/watch").json()[0]["late"] is False


def test_failed_operation_is_a_problem(client, instance, set_running):
    set_running(status="error", status_reason="Hết ổ đĩa")
    got, = client.get("/api/watch").json()[0]["problems"]
    assert got["code"] == "failed" and "Hết ổ đĩa" in got["text"]


def test_only_own_businesses(client, login_as, instance, create_business):
    create_business(slug="cua-nguoi-khac")
    assert len(client.get("/api/watch").json()) == 2
    assert login_as("lan@example.vn").get("/api/watch").json() == []


def test_every_code_has_words():
    assert set(GONE) == set(WORDS)
    for code in WORDS:
        text, todo = said(Problem(code=code, n=2, percent=90, gb=1, systems=["Odoo"]))
        assert "None" not in text and todo
    assert "x_moi" in said(Problem(code="x_moi"))[0]


def test_webhook_must_be_https(settings):
    with pytest.raises(ValueError, match="https"):
        Settings(**settings.model_dump() | {"alert_webhook_url": "http://x"})


# ---- đổi khóa


@pytest.fixture
def ready(instance, engine, set_running):
    with engine.begin() as c:
        c.execute(sa.text("UPDATE design.deployment SET result = 'accepted v1'"))
    set_running(bundle_version="0.20.0")


def test_change_the_key(client, ready, starter, engine, set_running):
    starter.answers = {"key.rotate": {"resealed": 7}}
    r = client.post(f"{ONE}/key")
    assert (r.status_code, r.json()) == (200, {"resealed": 7}) and starter.asked == [("key.rotate", {"by": "admin@example.vn"})]
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT actor FROM audit.entry WHERE action = 'instance.key_rotated'")).scalars().all() == ["admin@example.vn"]
    set_running(bundle_version="0.19.0")
    assert "Nâng cấp" in client.post(f"{ONE}/key").json()["detail"]
    set_running(bundle_version="0.20.0")
    starter.fail_with(InstanceRefused("không gọi được"))
    assert client.post(f"{ONE}/key").status_code == 503
