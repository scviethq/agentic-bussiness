"""Đăng nhập, quản trị người dùng và màn hình, đi qua đường HTTP như trình duyệt."""
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from login.second_step import code_at
from release_signing import sign

from instance_api.main import create_app

EXAMPLE = json.loads((Path(__file__).resolve().parents[3] / "schemas/blueprint/v1/examples/minh-phat.json").read_text())
PASSWORD = "mat-khau-thu-dai"


@pytest.fixture(autouse=True)
def empty(engine):
    with engine.begin() as c:
        c.execute(sa.text("TRUNCATE registry.app_user CASCADE"))


@pytest.fixture
def app(settings):
    with TestClient(create_app(settings)) as c:
        c.headers["origin"] = "http://testserver"
        yield c


@pytest.fixture
def released(app, signer):
    assert app.post("/internal/release", json=signer(blueprint=EXAMPLE)).status_code < 300


@pytest.fixture
def browser(app):
    """Một trình duyệt khác, chung máy chủ."""

    def new():
        b = TestClient(app.app)
        b.headers["origin"] = "http://testserver"
        return b

    return new


@pytest.fixture
def invite(app, keypair, settings):
    def go(email="quan-tri@example.vn", token="t-moi", **changes):
        payload = {"command": "admin.invite", "instance_id": settings.instance_id, "issued_at": datetime.now(UTC).isoformat(),
                   "args": {"by": "ba@example.vn", "email": email, "name": "Chị Thu", "token_hash": hashlib.sha256(token.encode()).hexdigest()} | changes}
        return app.post("/internal/command", json=sign(payload, keypair[0]).model_dump())

    return go


def finish(b, token="t-moi"):
    """Đặt mật khẩu rồi cài bước hai. Trả bí mật của ứng dụng xác thực."""
    assert b.post("/api/password", json={"token": token, "password": PASSWORD}).json()["next"] == "setup"
    setup = b.post("/api/second-step/setup").json()
    done = b.post("/api/second-step", json={"held": setup["held"], "code": now_code(setup["secret"])})
    assert done.status_code == 200 and done.json()["next"] is None, done.text
    return setup["secret"]


def now_code(secret, shift=0):
    return code_at(secret, int(datetime.now().timestamp()) // 30 + shift)


@pytest.fixture
def boss(app, invite):
    assert invite().status_code == 200
    finish(app)
    return app


def add(boss, browser, email="lan@example.vn", **more):
    made = boss.post("/api/people", json={"email": email, "name": "Lan", "roles": []} | more)
    assert made.status_code == 201, made.text
    b = browser()
    assert b.post("/api/password", json={"token": made.json()["token"], "password": PASSWORD}).status_code == 200
    who = next(p for p in boss.get("/api/people").json()["people"] if p["email"] == email)
    return b, who["id"]


REP = {"role_id": "role_sales_rep", "org_unit_id": "ou_trade_sales"}


# ---- đăng nhập


def test_admin_from_studio_sets_password_and_second_step(app, invite, browser):
    assert invite().status_code == 200
    assert app.get("/api/me").status_code == 401
    assert app.post("/api/password", json={"token": "t-moi", "password": "ngan"}).status_code == 422
    secret = finish(app)
    me = app.get("/api/me").json()
    assert (me["is_admin"], me["trial"], me["business"]) == (True, False, "Công ty Thử")
    assert browser().post("/api/password", json={"token": "t-moi", "password": PASSWORD}).status_code == 410
    # Lần sau: mật khẩu rồi mã. Mã vừa dùng thì không nhận lại.
    b = browser()
    assert b.post("/api/login", json={"email": " Quan-Tri@example.vn ", "password": PASSWORD}).json()["next"] == "code"
    assert b.get("/api/people").status_code == 401 and b.get("/api/me/menu").status_code == 401
    assert b.post("/api/second-step/setup").status_code == 409
    assert b.post("/api/second-step", json={"code": now_code(secret)}).status_code == 422
    assert b.post("/api/second-step", json={"code": now_code(secret, 1)}).json()["next"] is None
    assert b.get("/api/people").status_code == 200
    assert b.post("/api/logout").status_code == 204 and b.get("/api/me").status_code == 401


def test_cookie_is_locked_to_this_site(app, invite):
    invite()
    r = app.post("/api/password", json={"token": "t-moi", "password": PASSWORD}, headers={"x-forwarded-proto": "https", "origin": "https://testserver"})
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("__Host-workspace=") and all(x in cookie for x in ("HttpOnly", "Secure", "SameSite=strict", "Path=/")) and "Domain" not in cookie


@pytest.mark.parametrize("origin", ["http://khac.example.vn", None, "null"])
def test_writes_from_elsewhere_are_refused(app, origin):
    del app.headers["origin"]
    r = app.post("/api/login", json={"email": "a@example.vn", "password": "x"}, headers={"origin": origin} if origin else {})
    assert r.status_code == 403


def test_wrong_password_says_nothing_and_slows_down(boss, browser):
    b = browser()
    answers = [b.post("/api/login", json={"email": e, "password": "sai"}) for e in ("quan-tri@example.vn", "khong-co@example.vn")]
    assert {(a.status_code, a.json()["detail"]) for a in answers} == {(401, "Email hoặc mật khẩu không đúng")}
    codes = [b.post("/api/login", json={"email": "khong-co@example.vn", "password": "sai"}).status_code for _ in range(12)]
    assert codes[-1] == 429


def test_invite_is_signed_and_one_use(app, invite, settings):
    assert invite().status_code == 200
    finish(app)
    assert invite().status_code == 409  # gói tin cũ gửi lại
    assert invite(token="t-khac").status_code == 200
    assert app.get("/api/me").status_code == 200  # xin đường dẫn mới chưa làm mất phiên
    assert invite(token_hash="abc").status_code == 422


# ---- người dùng


def test_only_admin_manages_people(boss, browser, released):
    lan, lan_id = add(boss, browser, roles=[REP])
    assert lan.get("/api/people").status_code == 403
    assert lan.post("/api/people", json={"email": "x@example.vn", "name": "X", "roles": []}).status_code == 403
    assert lan.patch(f"/api/people/{lan_id}", json={"is_admin": True}).status_code == 403


def test_locking_out_ends_the_session(boss, browser):
    lan, lan_id = add(boss, browser)
    assert lan.get("/api/me").status_code == 200
    assert boss.patch(f"/api/people/{lan_id}", json={"active": False}).status_code == 200
    assert lan.get("/api/me").status_code == 401
    assert lan.post("/api/login", json={"email": "lan@example.vn", "password": PASSWORD}).status_code == 401
    assert boss.post(f"/api/people/{lan_id}/link").status_code == 409


def test_last_admin_stays(boss, browser):
    me = boss.get("/api/people").json()["people"][0]["id"]
    for change in ({"active": False}, {"is_admin": False}):
        assert boss.patch(f"/api/people/{me}", json=change).status_code == 409
    lan, lan_id = add(boss, browser)
    assert boss.patch(f"/api/people/{lan_id}", json={"is_admin": True}).status_code == 200
    assert lan.get("/api/people").status_code == 401  # phải đăng nhập lại và cài bước hai
    assert lan.post("/api/login", json={"email": "lan@example.vn", "password": PASSWORD}).json()["next"] == "setup"
    assert boss.patch(f"/api/people/{me}", json={"is_admin": False}).status_code == 200


def test_people_rules(boss, browser, released):
    add(boss, browser)
    post = lambda **b: boss.post("/api/people", json={"email": "moi@example.vn", "name": "Mới", "roles": []} | b)
    assert post(email="LAN@example.vn").status_code == 409
    assert post(trial=True, is_admin=True).status_code == 422
    assert post(name="hai\ndòng").status_code == 422
    assert post(roles=[REP | {"role_id": "role_la"}]).status_code == 422
    assert "moi@example.vn" not in [p["email"] for p in boss.get("/api/people").json()["people"]]
    _, trial = add(boss, browser, "thu@example.vn", trial=True)
    assert boss.patch(f"/api/people/{trial}", json={"is_admin": True}).status_code == 422
    assert boss.put(f"/api/people/{trial}/sources", json={"sources": {"sys_3": "7"}}).status_code == 409


def test_people_page_lists_choices(boss, released):
    got = boss.get("/api/people").json()
    assert {"id": "role_sales_rep", "name": "Nhân viên kinh doanh"} in got["roles"]
    assert got["org_units"][0]["id"] == "ou_group"
    assert [s["id"] for s in got["systems"]] == ["sys_3", "sys_4", "sys_5"]


# ---- màn hình


def test_trial_person_sees_only_own_sample_rows(boss, browser, released):
    lan, lan_id = add(boss, browser, trial=True, roles=[REP])
    add(boss, browser, "nam@example.vn", trial=True, roles=[REP])
    menu = lan.get("/api/me/menu").json()
    assert menu["sample"] and [m["view_id"] for m in menu["menu"]] == ["view_visits", "view_quick_order", "view_stock_lookup", "view_my_orders", "view_my_kpi"]
    assert "tool" not in json.dumps(menu)
    one = lan.get("/api/views/view_my_kpi/blocks/revenue").json()
    assert one["sample"] and one["rows"][0]["actual"] >= 0 and one["rows"][0]["target"] > 0
    orders = lan.get("/api/views/view_my_orders/blocks/list", params={"filters": json.dumps({"period": ["2026-01-01", "2026-12-31"]})}).json()
    assert orders["rows"] and all(r["order_id"].endswith(lan_id[:8]) for r in orders["rows"])
    # Trưởng phòng thấy cả hai người.
    head, _ = add(boss, browser, "binh@example.vn", trial=True, roles=[{"role_id": "role_dept_head", "org_unit_id": "ou_trade_sales"}])
    assert head.get("/api/views/view_my_orders/blocks/list").status_code == 404


def test_real_person_never_sees_made_up_numbers(boss, browser, released):
    lan, lan_id = add(boss, browser, roles=[REP])
    got = lan.get("/api/views/view_my_orders/blocks/list").json()
    assert (got["rows"], got["sample"]) == ([], False) and "Chưa có kết nối tới" in got["reason"]
    assert boss.put(f"/api/people/{lan_id}/sources", json={"sources": {"sys_3": " 17 "}}).status_code == 200
    assert next(p for p in boss.get("/api/people").json()["people"] if p["id"] == lan_id)["sources"] == {"sys_3": "17"}


def test_view_outside_the_menu_is_not_found_and_noted(boss, browser, released, engine):
    lan, lan_id = add(boss, browser, roles=[REP], trial=True)
    for view, block in (("view_receivables", "list"), ("view_khong_co", "list"), ("view_my_kpi", "la")):
        r = lan.get(f"/api/views/{view}/blocks/{block}")
        assert (r.status_code, r.json()["detail"]) == (404, "Bạn không có màn hình này")
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM audit.entry WHERE action = 'view.denied' AND actor = :u"), {"u": lan_id}).scalar_one() == 3
    boss.put(f"/api/people/{lan_id}/roles", json={"roles": []})
    assert lan.get("/api/views/view_my_kpi/blocks/revenue").status_code == 404
    assert lan.get("/api/me/menu").json()["menu"] == []


@pytest.mark.parametrize("filters", ['{"week": ["2026-01-01"]}', '{"week": ["2026-02-01", "2026-01-01"]}', '{"week": ["2020-01-01", "2026-01-01"]}',
                                     '{"week": [1, 2]}', '[]', 'hỏng', '{"week": {"a": 1}}'])
def test_bad_filters(boss, browser, released, filters):
    lan, _ = add(boss, browser, roles=[REP], trial=True)
    assert lan.get("/api/views/view_visits/blocks/calendar", params={"filters": filters}).status_code == 422


def test_no_release_yet(boss, browser):
    lan, _ = add(boss, browser)
    assert lan.get("/api/me/menu").json()["menu"] == []
    assert lan.get("/api/views/view_visits/blocks/calendar").status_code == 404
