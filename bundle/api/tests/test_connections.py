"""Trang Kết nối, và số liệu Odoo đi tới màn hình của đúng người."""
import json

import httpx
import pytest
import sqlalchemy as sa
from adapters import odoo as odoo_module

from .test_people import EXAMPLE, REP, add, app, boss, browser, empty, invite, released  # noqa: F401

FORM = {"url": "https://odoo.example.vn/odoo/sales", "database": "cty", "login": "doc@example.vn", "key": "khoa-bi-mat"}
TYPES = {"id": "integer", "name": "char", "partner_id": "many2one", "state": "selection", "amount_total": "monetary", "amount_untaxed": "monetary",
         "date_order": "datetime", "user_id": "many2one"}


@pytest.fixture(autouse=True)
def no_connections(engine):
    with engine.begin() as c:
        c.execute(sa.text("TRUNCATE registry.connection"))


@pytest.fixture
def remote(monkeypatch):
    """Một Odoo 19 giả. `asked` ghi địa chỉ và điều kiện của từng lần hỏi."""
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        body, path = json.loads(request.content), request.url.path
        if path == "/web/webclient/version_info":
            return httpx.Response(200, json={"result": {"server_version_info": [19, 0]}})
        asked.append((request.url.host, path, body))
        if request.headers["authorization"] != "bearer khoa-bi-mat":
            return httpx.Response(401, json={"name": "werkzeug.exceptions.Unauthorized", "message": "x"})
        _, _, _, model, method = path.split("/")
        if method == "fields_get":
            return httpx.Response(200, json={f: {"type": t} for f, t in TYPES.items()})
        if method == "has_access":
            return httpx.Response(200, json=model == "sale.order")
        if model == "calendar.event":
            return httpx.Response(403, json={"name": "odoo.exceptions.AccessError", "message": "x"})
        if model == "res.users":
            return httpx.Response(200, json=[{"id": 17, "name": "Lan", "login": "lan@example.vn", "company_ids": [1]}])
        return httpx.Response(200, json=[{"id": 1, "name": "S1", "partner_id": [3, "Đại lý A"], "state": "sale", "amount_total": 5, "amount_untaxed": 5, "date_order": "2026-12-30 01:00:00", "user_id": [17, "Lan"]}])

    monkeypatch.setattr(odoo_module, "open_client", lambda: httpx.Client(transport=httpx.MockTransport(answer)))
    return asked


def odoo_of(rows):
    return next(r for r in rows if r["system_id"] == "sys_3")


def test_only_admin_and_never_the_key(boss, browser, released, remote, engine):
    lan, _ = add(boss, browser)
    for method, path in (("GET", ""), ("PUT", "/sys_3"), ("POST", "/sys_3/check"), ("DELETE", "/sys_3"), ("GET", "/sys_3/people")):
        assert lan.request(method, f"/api/connections{path}", json=FORM if method == "PUT" else None).status_code == 403
    r = boss.put("/api/connections/sys_3", json=FORM)
    got = odoo_of(r.json())
    assert (got["url"], got["database"], got["login"], got["key_lost"]) == ("https://odoo.example.vn", "cty", "doc@example.vn", False)
    with engine.connect() as c:
        kept = c.execute(sa.text("SELECT string_agg(x, ' ') FROM (SELECT t::text x FROM registry.connection t UNION ALL SELECT t::text FROM audit.entry t) y")).scalar_one()
    assert "khoa-bi-mat" not in r.text + boss.get("/api/connections").text + kept


def test_check_says_what_can_be_read(boss, released, remote):
    check = odoo_of(boss.put("/api/connections/sys_3", json=FORM).json())["check"]
    assert (check["version"], check["reason"], check["can_write"]) == (19, None, True)
    items = {i["label"]: i for i in check["items"]}
    assert any("chưa được xem" in (i["reason"] or "") for i in items.values()) and any(i["reason"] is None and i["missing"] for i in items.values())


def test_key_stays_with_its_address(boss, released, remote):
    assert boss.put("/api/connections/sys_3", json=FORM | {"key": None}).status_code == 422
    boss.put("/api/connections/sys_3", json=FORM)
    assert boss.put("/api/connections/sys_3", json=FORM | {"key": ""}).status_code == 200
    remote.clear()
    assert boss.put("/api/connections/sys_3", json=FORM | {"key": "", "url": "https://ke-xau.example"}).status_code == 422
    assert remote == []


def test_wrong_key_is_kept_with_the_reason(boss, released, remote):
    got = odoo_of(boss.put("/api/connections/sys_3", json=FORM | {"key": "sai"}).json())
    assert "khóa API" in got["check"]["reason"] and got["check"]["items"] == []


@pytest.mark.parametrize("url", ["http://odoo.example.vn", "ftp://x", "https://", "https://a:b@odoo.example.vn", "https://x:abc", "javascript:alert(1)"])
def test_bad_address(boss, released, url):
    assert boss.put("/api/connections/sys_3", json=FORM | {"url": url}).status_code == 422


def test_other_software_is_not_offered(boss, released):
    assert boss.put("/api/connections/sys_1", json=FORM).status_code == 409 and boss.put("/api/connections/x", json=FORM).status_code == 404
    assert {r["system_id"]: r["way"] for r in boss.get("/api/connections").json()} == {"sys_1": "later", "sys_2": "later", "sys_3": "odoo", "sys_4": "later", "sys_5": "file"}
    assert boss.post("/api/connections/sys_3/check").status_code == 409


def test_a_person_sees_own_rows_from_odoo(boss, browser, released, remote):
    lan, lan_id = add(boss, browser, roles=[REP])
    path = "/api/views/view_my_orders/blocks/list"
    boss.put("/api/connections/sys_3", json=FORM)
    assert [s["linked"] for s in boss.get("/api/people").json()["systems"] if s["id"] == "sys_3"] == [True]
    assert boss.get("/api/connections/sys_3/people").json() == [{"id": "17", "name": "Lan", "email": "lan@example.vn"}]
    assert "mã nhân viên" in lan.get(path).json()["reason"]
    boss.put(f"/api/people/{lan_id}/sources", json={"sources": {"sys_3": "17"}})
    remote.clear()
    got = lan.get(path).json()
    assert [r["order_code"] for r in got["rows"]] == ["S1"] and got["sample"] is False
    asked = next(b for _, p, b in remote if p == "/json/2/sale.order/search_read")
    assert ["user_id", "in", [17]] in asked["domain"]
    assert boss.delete("/api/connections/sys_3").status_code == 200
    assert "Chưa có kết nối tới" in lan.get(path).json()["reason"]


def test_key_from_another_server_must_be_typed_again(boss, released, remote, app):  # noqa: F811
    from login import Box
    boss.put("/api/connections/sys_3", json=FORM)
    app.app.state.box = app.app.state.connections.box = Box(Box.new_key())
    assert odoo_of(boss.get("/api/connections").json())["key_lost"] is True
    assert boss.post("/api/connections/sys_3/check").status_code == 409


def test_writing_is_off_until_the_admin_turns_it_on(boss, browser, released, remote, engine):
    lan, lan_id = add(boss, browser, roles=[REP])
    assert boss.post("/api/connections/sys_3/write", json={"on": True}).status_code == 409  # chưa nối
    assert odoo_of(boss.put("/api/connections/sys_3", json=FORM).json())["write_on"] is False
    assert lan.post("/api/connections/sys_3/write", json={"on": True}).status_code == 403
    adapter = lambda: boss.app.state.connections.adapter("sys_3")
    assert "chưa bật" in adapter().refuses_to_write("order")
    assert odoo_of(boss.post("/api/connections/sys_3/write", json={"on": True}).json())["write_on"] is True
    assert adapter().refuses_to_write("order") is None and "là ai trong Odoo" in adapter().refuses_to_write("order", lan_id)
    boss.put(f"/api/people/{lan_id}/sources", json={"sources": {"sys_3": "17"}})
    assert adapter().refuses_to_write("order", lan_id) is None and adapter().refuses_to_write("customer")
    # Đổi khóa thì phải bật lại: tài khoản mới có thể là tài khoản khác hẳn.
    assert odoo_of(boss.put("/api/connections/sys_3", json=FORM).json())["write_on"] is False
    boss.post("/api/connections/sys_3/write", json={"on": True})
    assert odoo_of(boss.post("/api/connections/sys_3/write", json={"on": False}).json())["write_on"] is False
    with engine.connect() as c:
        said = c.execute(sa.text("SELECT count(*) FROM audit.entry WHERE action LIKE 'connection.write%'")).scalar_one()
    assert said >= 3


def test_read_only_account_cannot_be_turned_on(boss, released, remote, monkeypatch):
    boss.put("/api/connections/sys_3", json=FORM)
    monkeypatch.setattr(odoo_module.Odoo, "writes", lambda *_: False)
    r = boss.post("/api/connections/sys_3/write", json={"on": True})
    assert r.status_code == 409 and "không có quyền ghi" in r.json()["detail"]
