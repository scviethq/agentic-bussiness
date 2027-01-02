"""Bản chạy tự xét mình, và đổi khóa mã hóa."""
import json
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa
from engine.clock import MISSED, NOBODY
from engine.connections import recheck_due
from engine.privacy import Dictionary
from engine.rekey import SEALED
from engine.vault import open_box
from fastapi.testclient import TestClient
from release_signing import sign

from instance_api import accounts
from instance_api.main import create_app

from .test_commands import beat
from .test_connections import FORM, no_connections, odoo_of, remote  # noqa: F401
from .test_people import app, boss, browser, empty, invite, released  # noqa: F401


@pytest.fixture(autouse=True)
def quiet(engine, monkeypatch):
    with engine.begin() as c:
        c.execute(sa.text("TRUNCATE registry.sso, runtime.schedule_slot, runtime.schedule_clock, runtime.workflow_run, privacy.subject CASCADE"))
    calls = {"real_on_at": None, "down": None, "key": True, "near": False, "budget": None, "spent": 0, "stops": False}
    monkeypatch.setattr("instance_api.watch.Ai", lambda engine: type("Ai", (), {"status": lambda self: calls})())
    return calls


@pytest.fixture
def tell(app, keypair, settings):  # noqa: F811
    def go(command, **args):
        payload = {"command": command, "instance_id": settings.instance_id, "issued_at": datetime.now(UTC).isoformat(), "args": args}
        r = app.post("/internal/command", json=sign(payload, keypair[0]).model_dump())
        assert r.status_code == 200, r.text
        return r.json()

    return go


@pytest.fixture
def well(app, engine, settings):  # noqa: F811
    beat(engine, settings.bundle_version)


def codes(tell):
    return [p["code"] for p in tell("watch.state")["problems"]]


def test_nothing_to_say(tell, released, well):  # noqa: F811
    assert codes(tell) == []


def test_before_the_first_release(tell, engine):
    beat(engine, None)
    assert codes(tell) == ["engine_down"]


def person(c, id, trial=False):
    c.execute(sa.text("INSERT INTO registry.app_user (id, name, trial) VALUES (:i, 'Trần Thị Lan', :t)"), {"i": id, "t": trial})


def test_stuck_runs_of_real_people_only(tell, released, well, engine):  # noqa: F811
    with engine.begin() as c:
        person(c, "u_that")
        person(c, "u_thu", trial=True)
        for who in ("u_that", "u_thu"):
            c.execute(sa.text("INSERT INTO runtime.workflow_run (id, request_id, workflow_id, release_seq, org_unit_id, requester, input, status) "
                              "VALUES (gen_random_uuid(), :u, 'wf_quick_order', 1, 'ou_trade_sales', :u, '{}', 'exception')"), {"u": who})
    got = tell("watch.state")
    assert [(p["code"], p["n"]) for p in got["problems"]] == [("runs_stuck", 1)]
    assert "Lan" not in json.dumps(got, ensure_ascii=False) and "u_that" not in json.dumps(got)


def test_schedule(tell, released, well, engine):  # noqa: F811
    now = datetime.now(UTC)
    with engine.begin() as c:
        c.execute(sa.text("INSERT INTO runtime.schedule_clock (at) VALUES (:t)"), {"t": now - timedelta(minutes=31)})
        for day, unit, why in ((0, "a", MISSED), (0, "b", f"{NOBODY} Kế toán trưởng"), (0, "c", "Giờ chạy vừa đổi"), (3, "a", MISSED)):
            c.execute(sa.text("INSERT INTO runtime.schedule_slot (duty_id, org_unit_id, day, planned_at, skipped_reason) VALUES ('d', :u, :y, :t, :w)"),
                      {"u": unit, "y": (now - timedelta(days=day)).date(), "t": now - timedelta(days=day, hours=1), "w": why})
    assert tell("watch.state")["problems"] == [{"code": "schedule_stopped"}, {"code": "schedule_missed", "n": 1}, {"code": "schedule_nobody", "n": 1}]
    beat(engine, None)  # bộ máy dừng thì đồng hồ đứng là chuyện đương nhiên, nói một lần thôi
    assert codes(tell) == ["engine_down", "schedule_missed", "schedule_nobody"]


def test_connection_breaks_and_comes_back(tell, boss, released, well, remote, engine, app):  # noqa: F811
    boss.put("/api/connections/sys_3", json=FORM)
    connections = app.app.state.connections
    assert codes(tell) == [] and recheck_due(connections) == []
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.connection SET checked_at = now() - interval '61 minutes', key_sealed = :k"),
                  {"k": app.app.state.box.seal("da-bi-thu-hoi", 'connection:["sys_3", "https://odoo.example.vn", "cty", "doc@example.vn"]')})
    assert recheck_due(connections) == ["sys_3"]
    got = tell("watch.state")["problems"]
    assert [p["code"] for p in got] == ["connection_broken"] and len(got[0]["systems"]) == 1
    boss.put("/api/connections/sys_3", json=FORM)
    assert codes(tell) == []


def test_ai(tell, released, well, quiet):  # noqa: F811
    quiet |= {"down": "x", "near": True, "budget": 1000, "spent": 856}
    assert tell("watch.state")["problems"] == [{"code": "ai_budget", "percent": 86, "stops": False}]  # AI chưa bật thì không cần khóa
    quiet |= {"real_on_at": "2026-12-31"}
    assert codes(tell) == ["ai_down", "ai_budget"]


@pytest.fixture
def secrets(boss, released, remote, app, engine):  # noqa: F811
    """Mọi loại bí mật mà một bản chạy giữ, ghi bằng đúng đường của phần mềm. Trả hàm đọc lại tất cả."""
    from instance_api import sso_api

    state = app.app.state
    boss.put("/api/connections/sys_3", json=FORM)
    with engine.begin() as c:
        c.execute(sa.text("INSERT INTO registry.sso (kind, place, client_id, secret_sealed, origin) VALUES ('google', 'example.vn', 'id-1', :s, 'x')"),
                  {"s": state.box.seal("khoa-google", sso_api._about("google", "example.vn", "id-1"))})
        boss_id = c.execute(sa.text("SELECT user_id FROM registry.account")).scalar_one()
    words = Dictionary(engine, state.box, "real")
    code = words.people([("sys_3", "customer", "7")])["sys_3", "customer", "7"]
    words.remember([(code, "name", "Trần Thị Lan"), (code, "phone", "0901234567")])

    def read(box):
        from engine.connections import load

        words = Dictionary(engine, box, "real")
        words.shown_in("chat:1", [code])
        with engine.connect() as c:
            return {"odoo": load(c, box, "sys_3").login.key, "sso": sso_api.load(c, box).provider.client_secret, "code": accounts.readable(c, box, boss_id),
                    "found": words.scan("gọi trần thị lan số 0901 234 567").text, "shown": words.reveal(f"{code} {code}.phone", "chat:1", None)}

    before = read(state.box)
    assert before == {"odoo": "khoa-bi-mat", "sso": "khoa-google", "code": True, "found": f"gọi {code} số {code}.phone", "shown": "Trần Thị Lan 0901234567"}
    return lambda box: read(box) == before


def sealed(engine):
    with engine.connect() as c:
        return {(t, v) for t, _, column, _ in SEALED for v in c.execute(sa.text(f"SELECT {column} FROM {t} WHERE {column} IS NOT NULL")).scalars()}


def test_changing_the_key(secrets, tell, app, settings, engine):  # noqa: F811
    worker = open_box(settings.secrets_dir)  # tiến trình kia, mở khóa từ trước
    worker.seal("x", "x")
    old, was = worker.boxes()[0], sealed(engine)
    assert tell("key.rotate", by="ba@example.vn") == {"resealed": 5}
    now = sealed(engine)
    assert len(now) == len(was) and not now & was
    assert secrets(app.app.state.box) and secrets(worker)
    assert old.open(worker.seal("x", "x"), "x") is None  # ghi bằng khóa mới, không phải khóa cũ
    # Khóa cũ không mở được gì nữa.
    with engine.connect() as c:
        rows = [(about(r), r[column]) for t, _, column, about in SEALED for r in c.execute(sa.text(f"SELECT * FROM {t} WHERE {column} IS NOT NULL")).mappings()]
    assert len(rows) == 5 and all(old.open(text, about) is None for about, text in rows)
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT actor FROM audit.entry WHERE action = 'key.rotated'")).scalars().all()[-1] == "ba@example.vn"


def test_backup_from_before_the_change(secrets, app, settings, engine):  # noqa: F811
    """Cũng là trường hợp bị ngắt giữa lúc đổi: file khóa đã mới mà CSDL còn dưới khóa cũ."""
    was = sealed(engine)
    open_box(settings.secrets_dir).turn()
    with TestClient(create_app(settings)) as again:
        assert not sealed(engine) & was and secrets(again.app.state.box)


def test_same_value_written_during_the_change(secrets, app, settings, engine):  # noqa: F811
    """Bên kia đã tính dấu bằng khóa mới trước khi dòng cũ được mã hóa lại: còn một dòng, không lỗi."""
    vault = app.app.state.box
    with engine.connect() as c:
        code = c.execute(sa.text("SELECT code FROM privacy.subject")).scalar_one()
    vault.turn()
    Dictionary(engine, vault, "real").remember([(code, "phone", "0901234567")])
    with TestClient(create_app(settings)):
        with engine.connect() as c:
            assert c.execute(sa.text("SELECT count(*) FROM privacy.entry WHERE part = 'phone'")).scalar_one() == 1
        assert secrets(vault)


def test_every_sealed_column_is_known(engine):
    with engine.connect() as c:
        there = {(f"{s}.{t}", n) for s, t, n in c.execute(sa.text("SELECT table_schema, table_name, column_name FROM information_schema.columns WHERE column_name LIKE '%sealed'"))}
    assert there == {(t, column) for t, _, column, _ in SEALED}
