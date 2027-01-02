"""Đăng nhập bằng tài khoản công ty, đi qua đường HTTP như trình duyệt. Bên giữ tài khoản là giả, chữ ký là thật."""
import hashlib
import json
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
import sqlalchemy as sa
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from login import Box
from login.oidc import Oidc
from login.second_step import code_at
from release_signing import sign

from instance_api.main import create_app

PASSWORD = "mat-khau-thu-dai"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
SETUP = {"kind": "other", "place": "https://id.example.vn", "client_id": "ung-dung", "secret": "khoa-cong-ty"}


class Idp:
    down = False
    email, subject = "lan@example.vn", "ma-lan"
    nonce = ""

    def __call__(self, r):
        if self.down:
            raise httpx.ConnectError("x")
        if r.url.path.endswith("openid-configuration"):
            return httpx.Response(200, json={"issuer": "https://id.example.vn", "authorization_endpoint": "https://id.example.vn/vao",
                                             "token_endpoint": "https://id.example.vn/token", "jwks_uri": "https://id.example.vn/keys"})
        if r.url.path == "/keys":
            return httpx.Response(200, json={"keys": [{**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key())), "kid": "k"}]})
        now = int(time.time())
        return httpx.Response(200, json={"id_token": jwt.encode({"iss": "https://id.example.vn", "aud": "ung-dung", "sub": self.subject, "email": self.email,
                                                                 "iat": now, "exp": now + 60, "nonce": self.nonce}, KEY, "RS256", headers={"kid": "k"})})


@pytest.fixture(autouse=True)
def empty(engine):
    with engine.begin() as c:
        c.execute(sa.text("TRUNCATE registry.app_user, registry.sso CASCADE"))


@pytest.fixture
def idp():
    return Idp()


@pytest.fixture
def app(settings, idp):
    with TestClient(create_app(settings), follow_redirects=False) as c:
        c.headers["origin"] = "http://testserver"
        c.app.state.oidc = Oidc(httpx.Client(transport=httpx.MockTransport(idp)))
        yield c


@pytest.fixture
def browser(app):
    def new():
        b = TestClient(app.app, follow_redirects=False)
        b.headers["origin"] = "http://testserver"
        return b

    return new


@pytest.fixture
def boss(app, keypair, settings):
    args = {"by": "ba@example.vn", "email": "quan-tri@example.vn", "name": "Chị Thu", "token_hash": hashlib.sha256(b"t").hexdigest()}
    payload = {"command": "admin.invite", "instance_id": settings.instance_id, "issued_at": datetime.now(UTC).isoformat(), "args": args}
    assert app.post("/internal/command", json=sign(payload, keypair[0]).model_dump()).status_code == 200
    app.post("/api/password", json={"token": "t", "password": PASSWORD})
    s = app.post("/api/second-step/setup").json()
    assert app.post("/api/second-step", json={"held": s["held"], "code": code_at(s["secret"], int(time.time()) // 30)}).status_code == 200
    app.secret = s["secret"]
    return app


@pytest.fixture
def ready(boss):
    """Đã khai tài khoản công ty và đã thêm Lan."""
    assert boss.put("/api/sso/setup", json=SETUP).status_code == 200
    made = boss.post("/api/people", json={"email": "lan@example.vn", "name": "Lan", "roles": []}).json()
    boss.token = made["token"]
    return boss


def leave(b, choose=""):
    r = b.get(f"/api/sso/start{choose}")
    assert r.status_code == 303
    return {k: v[0] for k, v in parse_qs(urlsplit(r.headers["location"]).query).items()}


def enter(b, idp, **change):
    """Đi một vòng. Trả mã kết quả mà trang đăng nhập nhận được."""
    asked = leave(b)
    idp.nonce = asked["nonce"]
    r = b.get("/api/sso/callback", params={"state": asked["state"], "code": "ma", **change})
    assert r.status_code == 303 and r.headers["location"].startswith("/#/dang-nhap/")
    return r.headers["location"].rsplit("/", 1)[1]


def person(boss, email="lan@example.vn"):
    return next(p for p in boss.get("/api/people").json()["people"] if p["email"] == email)


def test_first_time_matches_the_email_then_the_person(ready, browser, idp):
    b = browser()
    assert b.get("/api/sso").json() == {"on": True, "kind": "other", "required": False}
    assert enter(b, idp) == "xong"
    assert b.get("/api/me").json()["email"] == "lan@example.vn"
    assert person(ready)["sso"] and ready.get("/api/sso/setup").json()["linked"] == 1
    idp.email = "lan.moi@example.vn"  # đổi email ở công ty: vẫn là người đó
    assert enter(b := browser(), idp) == "xong" and b.get("/api/me").json()["email"] == "lan@example.vn"


def test_old_email_given_to_somebody_else(ready, browser, idp):
    assert enter(browser(), idp) == "xong"
    idp.subject = "ma-nguoi-moi"
    assert enter(b := browser(), idp) == "nguoi-khac" and b.get("/api/me").status_code == 401
    assert ready.delete(f"/api/people/{person(ready)['id']}/sso").json()[-1]["sso"] is False
    assert enter(browser(), idp) == "xong"


def test_who_is_turned_away(ready, browser, idp):
    idp.email, idp.subject = "la@example.vn", "la"
    assert enter(b := browser(), idp) == "chua-them" and b.get("/api/me").status_code == 401
    ready.post("/api/people", json={"email": "thu@example.vn", "name": "Thử", "trial": True, "roles": []})
    idp.email, idp.subject = "thu@example.vn", "thu"
    assert enter(browser(), idp) == "chua-them"
    ready.patch(f"/api/people/{person(ready)['id']}", json={"active": False})
    idp.email, idp.subject = "lan@example.vn", "ma-lan"
    assert enter(browser(), idp) == "bi-khoa"


def test_locking_someone_ends_their_company_session(ready, browser, idp):
    enter(b := browser(), idp)
    ready.patch(f"/api/people/{person(ready)['id']}", json={"active": False})
    assert b.get("/api/me").status_code == 401 and enter(b, idp) == "bi-khoa"


def test_only_the_browser_that_started_can_finish(ready, browser, idp):
    a, b = browser(), browser()
    asked = leave(a)
    idp.nonce = asked["nonce"]
    given = {"state": asked["state"], "code": "ma"}
    assert b.get("/api/sso/callback", params=given).headers["location"].endswith("het-han")
    assert a.get("/api/sso/callback", params=given | {"state": "khac"}).headers["location"].endswith("het-han")
    assert a.get("/api/sso/callback", params=given).headers["location"].endswith("het-han")  # một lần sai là phải bắt đầu lại
    assert a.get("/api/me").status_code == 401


def test_cookie_of_the_round_trip(ready, browser):
    r = browser().get("/api/sso/start", headers={"x-forwarded-proto": "https"})
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("__Host-sso=") and all(x in cookie for x in ("HttpOnly", "Secure", "SameSite=lax", "Path=/", "Max-Age=600"))
    asked = {k: v[0] for k, v in parse_qs(urlsplit(r.headers["location"]).query).items()}
    assert asked["redirect_uri"] == "http://testserver/api/sso/callback" and asked["state"] not in cookie


def test_took_too_long(ready, browser, idp, monkeypatch):
    from instance_api import sso_api

    b = browser()
    asked = leave(b)
    idp.nonce, real = asked["nonce"], time.time
    monkeypatch.setattr(sso_api.time, "time", lambda: real() + 700)
    b.cookies.set("sso", b.cookies["sso"])
    assert b.get("/api/sso/callback", params={"state": asked["state"], "code": "ma"}).headers["location"].endswith("het-han")


def test_reasons(ready, browser, idp):
    assert enter(browser(), idp, error="access_denied", code="") == "thoi"
    assert enter(browser(), idp, error="<script>", code="") == "khong-nhan"
    b = browser()
    asked = leave(b)
    idp.down = True
    assert b.get("/api/sso/callback", params={"state": asked["state"], "code": "ma"}).headers["location"].endswith("khong-goi-duoc")
    told = ready.get("/api/sso/setup").json()
    assert "Không gọi được" in told["problem"] and told["problem_at"]
    idp.down, idp.nonce = False, ""
    assert enter(browser(), idp) == "xong" and ready.get("/api/sso/setup").json()["problem"] is None


def test_admin_still_needs_the_code(boss, browser, idp):
    boss.put("/api/sso/setup", json=SETUP)
    idp.email = "quan-tri@example.vn"
    b = browser()
    assert enter(b, idp) == "xong" and b.get("/api/me").json()["next"] == "code" and b.get("/api/people").status_code == 401
    assert b.post("/api/second-step", json={"code": code_at(boss.secret, int(time.time()) // 30 + 1)}).json()["next"] is None
    assert b.get("/api/people").status_code == 200


def test_company_session_lasts_half_a_day(ready, browser, idp, engine):
    enter(b := browser(), idp)
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.login_session SET created_at = :t WHERE sso"), {"t": datetime.now(UTC) - timedelta(hours=11)})
    assert b.get("/api/me").status_code == 200
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.login_session SET created_at = :t"), {"t": datetime.now(UTC) - timedelta(hours=13)})
    assert b.get("/api/me").status_code == 401 and ready.get("/api/me").status_code == 200


def test_required(ready, browser, idp):
    lan = browser()
    assert lan.post("/api/password", json={"token": ready.token, "password": PASSWORD}).status_code == 200
    assert ready.post("/api/sso/required", json={"on": True}).status_code == 409  # chưa ai vào được bằng cách này
    company = browser()
    assert enter(company, idp) == "xong"
    made = ready.post("/api/people", json={"email": "binh@example.vn", "name": "Bình", "roles": []}).json()["token"]
    assert ready.post("/api/sso/required", json={"on": True}).json()["required"] is True
    assert lan.get("/api/me").status_code == 401 and company.get("/api/me").status_code == 200 and ready.get("/api/me").status_code == 200
    r = lan.post("/api/login", json={"email": "lan@example.vn", "password": PASSWORD})
    assert (r.status_code, "tài khoản công ty" in r.json()["detail"]) == (403, True)
    assert lan.post("/api/login", json={"email": "lan@example.vn", "password": "sai"}).status_code == 401
    assert browser().post("/api/password", json={"token": made, "password": PASSWORD}).status_code == 422
    assert ready.post("/api/people", json={"email": "cuc@example.vn", "name": "Cúc", "roles": []}).json() == {"token": None}
    assert ready.post(f"/api/people/{person(ready)['id']}/link").status_code == 409
    assert browser().post("/api/login", json={"email": "quan-tri@example.vn", "password": PASSWORD}).json()["next"] == "code"
    trial = ready.post("/api/people", json={"email": "thu@example.vn", "name": "Thử", "trial": True, "roles": []}).json()["token"]
    assert browser().post("/api/password", json={"token": trial, "password": PASSWORD}).status_code == 200
    ready.post("/api/sso/required", json={"on": False})
    assert lan.post("/api/login", json={"email": "lan@example.vn", "password": PASSWORD}).status_code == 200


def test_setup_keeps_the_secret(ready, engine, browser, idp):
    shown = ready.get("/api/sso/setup")
    assert "khoa-cong-ty" not in shown.text and shown.json()["back"] == "http://testserver/api/sso/callback"
    with engine.connect() as c:
        assert "khoa-cong-ty" not in str(c.execute(sa.text("SELECT * FROM registry.sso")).one()) + str(c.execute(sa.text("SELECT data FROM audit.entry")).all())
    assert ready.put("/api/sso/setup", json={**SETUP, "secret": None}).status_code == 200
    assert ready.put("/api/sso/setup", json={**SETUP, "secret": None, "client_id": "khac"}).status_code == 422
    enter(browser(), idp)
    assert ready.put("/api/sso/setup", json={**SETUP, "client_id": "khac"}).json()["linked"] == 0
    assert ready.delete("/api/sso/setup").json()["kind"] is None and browser().get("/api/sso").json()["on"] is False
    assert browser().get("/api/sso/start").headers["location"] == "/#/dang-nhap/tat"


def test_setup_is_checked_before_it_is_saved(boss, idp):
    for bad in ({"place": "id.example.vn"}, {"place": "https://a@id.example.vn"}, {"kind": "google", "place": "khong phai"}, {"kind": "microsoft", "place": "common"}, {"client_id": "a b"}):
        assert boss.put("/api/sso/setup", json=SETUP | bad).status_code == 422, bad
    assert boss.put("/api/sso/setup", json=SETUP | {"place": "http://id.example.vn"}).status_code == 422  # không mã hóa
    idp.down = True
    assert boss.put("/api/sso/setup", json=SETUP).status_code == 503
    assert boss.get("/api/sso/setup").json()["kind"] is None


def test_cannot_be_pointed_at_the_server_itself(settings, boss, monkeypatch):
    from adapters.outbound import open_client

    monkeypatch.delenv("ALLOW_PRIVATE_SOURCES", raising=False)
    boss.app.state.oidc = Oidc(open_client())
    r = boss.put("/api/sso/setup", json=SETUP | {"place": "https://127.0.0.1:55433"})
    assert r.status_code == 422 and "mạng nội bộ" in r.json()["detail"]


def test_only_admins_set_it_up(ready, browser, idp):
    enter(b := browser(), idp)
    assert {b.get("/api/sso/setup").status_code, b.put("/api/sso/setup", json=SETUP).status_code, b.post("/api/sso/required", json={"on": True}).status_code,
            b.delete("/api/sso/setup").status_code} == {403}
    assert browser().get("/api/sso/setup").status_code == 401


@pytest.fixture
def watched(ready, keypair, settings):
    def go():
        payload = {"command": "watch.state", "instance_id": settings.instance_id, "issued_at": datetime.now(UTC).isoformat(), "args": {}}
        return "sso_broken" in [p["code"] for p in ready.post("/internal/command", json=sign(payload, keypair[0]).model_dump()).json()["problems"]]

    return go


def test_studio_is_told_when_nobody_can_enter(ready, browser, idp, watched, signer, monkeypatch):
    ready.post("/internal/release", json=signer())
    idp.email = "khach@example.vn"
    enter(browser(), idp)
    assert not watched()  # một người không được vào là chuyện của riêng người đó
    idp.down, ready.app.state.oidc._known = True, {}
    browser().get("/api/sso/start")
    assert watched()
    idp.down, idp.email = False, "lan@example.vn"
    enter(browser(), idp)
    assert not watched()
    ready.app.state.box = Box(Box.new_key())
    assert watched()


def test_restored_on_another_server(ready, browser):
    ready.app.state.box = Box(Box.new_key())
    assert browser().get("/api/sso").json()["on"] is False
    assert browser().get("/api/sso/start").headers["location"].endswith("tat")
