import concurrent.futures
import logging
import hashlib
import threading
import time

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from login import Box
from login.second_step import code_at

from control import accounts
from control.api import create_app
from control.db import make_engine
from control.models import User

from .conftest import ORIGIN, every_route

PASSWORD = "mật khẩu của Lan đây"
STUDIO = "https://studio.example.vn"
WRONG = "Email hoặc mật khẩu không đúng"


@pytest.fixture
def lan(session):
    user = User(email="lan@example.vn", name="Lan", password_hash=accounts.hash_password(PASSWORD))
    session.add(user)
    session.commit()
    return user


@pytest.fixture
def link(session, lan):
    token = accounts.issue_link(session, lan)
    session.commit()
    return token


@pytest.fixture
def https_client(settings, starter):
    settings.studio_origin = STUDIO
    with TestClient(create_app(settings, starter), base_url=STUDIO, headers={"Origin": STUDIO}) as c:
        yield c


@pytest.fixture
def two_step(settings, starter):
    """Studio có STUDIO_SECRET_KEY, hai trình duyệt."""
    settings.studio_secret_key = Box.new_key()
    with TestClient(create_app(settings, starter), headers={"Origin": ORIGIN}) as c:
        c.other = TestClient(c.app, headers={"Origin": ORIGIN})
        yield c


def install(client) -> str:
    setup = client.post("/api/second-step/setup").json()
    r = client.post("/api/second-step", json={"code": code_at(setup["secret"], int(time.time()) // 30), "held": setup["held"]})
    assert r.status_code == 200 and r.json()["next"] is None, r.text
    return setup["secret"]


def login(client, password=PASSWORD, email="lan@example.vn", ip=None):
    return client.post("/api/login", json={"email": email, "password": password}, headers={"X-Real-IP": ip} if ip else {})


def test_login_me_logout(raw_client, lan):
    assert raw_client.get("/api/me").status_code == 401
    r = login(raw_client, email=" LAN@example.vn")
    assert r.status_code == 200 and r.json() == {"email": "lan@example.vn", "name": "Lan", "is_admin": False, "next": None}
    assert raw_client.get("/api/me").json() == r.json()
    kept = dict(raw_client.cookies)
    assert raw_client.post("/api/logout").status_code == 204
    assert raw_client.get("/api/me").status_code == 401
    raw_client.cookies.update(kept)  # ai đó giữ lại cookie cũ
    assert raw_client.get("/api/me").status_code == 401


def test_login_sets_a_locked_down_cookie(https_client, lan):
    cookie = login(https_client).headers["set-cookie"].lower()
    assert cookie.startswith("__host-studio=") and "domain=" not in cookie
    assert all(x in cookie for x in ("httponly", "secure", "samesite=strict", "path=/"))
    assert https_client.get("/api/me").status_code == 200


def test_cookie_on_a_developer_machine(raw_client, lan):
    cookie = login(raw_client).headers["set-cookie"].lower()
    assert cookie.startswith("studio=") and "secure" not in cookie and "httponly" in cookie


@pytest.mark.parametrize("origin", [None, "https://thu-lan.example.vn", "null", ORIGIN + "/", ORIGIN + ".example.vn"])
def test_orders_from_another_site_are_refused(client, business, origin, starter):
    """Trang của một doanh nghiệp cùng tên miền gốc: trình duyệt vẫn gửi kèm cookie của BA."""
    browser = TestClient(client.app, cookies=client.cookies, headers={"Origin": origin} if origin else {})
    r = browser.post(f"/api/businesses/{business['slug']}/publish")
    assert r.status_code == 403 and starter.started == []
    assert login(browser).status_code == 403
    assert browser.get("/api/me").status_code == 200  # chỉ xem thì không cần Origin


FOR_SITES = {("GET", "/api/site/install.sh"), ("POST", "/api/site/join")}  # server của khách lúc chưa có khóa


def test_every_route_needs_login_except_the_open_ones(raw_client):
    routes = every_route(raw_client.app)
    assert len(routes) > 15 and all(path.startswith("/api/") for _, path in routes)
    is_open = {("POST", "/api/login"), ("POST", "/api/password"), ("GET", "/api/health"), *FOR_SITES}
    codes = {(m, p): raw_client.request(m, p.replace("{", "").replace("}", "")).status_code for m, p in routes}
    assert {k for k, code in codes.items() if code != 401} == is_open


def test_old_shared_token_is_gone(raw_client):
    assert raw_client.get("/api/businesses", headers={"Authorization": "Bearer test-admin-token"}).status_code == 401


def test_same_answer_for_unknown_locked_and_unset(raw_client, session, lan):
    session.add_all([User(email="khoa@example.vn", active=False, password_hash=lan.password_hash),
                     User(email="moi@example.vn")])
    session.commit()
    answers = {(r.status_code, r.json()["detail"]) for r in (
        login(raw_client, email=e, ip=f"10.0.0.{i}")
        for i, e in enumerate(["la@example.vn", "khoa@example.vn", "moi@example.vn", "khong phai email", "x\x00@example.vn"]))}
    answers.add((lambda r: (r.status_code, r.json()["detail"]))(login(raw_client, "sai mật khẩu rồi")))
    assert answers == {(401, WRONG)}


def test_sixth_try_is_refused_even_if_right(raw_client, lan):
    for _ in range(5):
        assert login(raw_client, "sai", ip="10.0.0.1").status_code == 401
    r = login(raw_client, ip="10.0.0.1", email="LAN@example.vn")
    assert r.status_code == 429 and "phút" in r.json()["detail"] and int(r.headers["retry-after"]) > 0
    assert login(raw_client, ip="10.0.0.2").status_code == 200  # người thật ở chỗ khác vẫn vào được
    raw_client.app.state.attempts.clock = lambda now=raw_client.app.state.attempts.clock(): now + 15 * 60 + 1
    assert login(raw_client, ip="10.0.0.1").status_code == 200


def test_success_clears_earlier_mistakes(raw_client, lan):
    for _ in range(3):
        for _ in range(4):
            assert login(raw_client, "sai").status_code == 401
        assert login(raw_client).status_code == 200


def test_one_address_trying_many_emails_is_stopped(raw_client, monkeypatch):
    monkeypatch.setattr(accounts, "verify_password", lambda *a: False)  # khỏi băm 30 lần
    codes = [login(raw_client, "sai", email=f"nguoi{i}@example.vn", ip="10.0.0.1").status_code for i in range(31)]
    assert codes == [401] * 30 + [429]


def test_set_password_with_the_link(raw_client, link, session):
    r = raw_client.post("/api/password", json={"token": link, "password": "một câu dài dễ nhớ"})
    assert r.status_code == 200 and r.json()["email"] == "lan@example.vn"
    assert raw_client.get("/api/me").status_code == 200
    again = raw_client.post("/api/password", json={"token": link, "password": "một câu dài dễ nhớ"})
    assert again.status_code == 410 and "xin quản trị" in again.json()["detail"]


def test_opening_the_link_does_not_use_it(raw_client, link):
    for path in ("/api/password", f"/api/password/{link}", f"/api/password?token={link}", "/api/health"):
        raw_client.get(path)
    assert raw_client.post("/api/password", json={"token": link, "password": "một câu dài dễ nhớ"}).status_code == 200


def test_weak_password_is_explained_and_link_still_works(raw_client, link):
    r = raw_client.post("/api/password", json={"token": link, "password": "ngắn"})
    assert r.status_code == 422 and r.json()["detail"] == "Mật khẩu cần ít nhất 12 ký tự"
    assert raw_client.post("/api/password", json={"token": link, "password": "một câu dài dễ nhớ"}).status_code == 200


def test_secrets_never_in_log_or_audit(raw_client, link, lan, caplog, session):
    caplog.set_level(logging.DEBUG)
    login(raw_client, "sai nhưng vẫn là bí mật")
    login(raw_client)
    raw_client.post("/api/password", json={"token": link, "password": "một câu dài dễ nhớ"})
    raw_client.post("/api/password", json={"token": link, "password": ["một câu dài dễ nhớ"]})
    rows = session.execute(sa.text("SELECT action, actor, data::text FROM audit.entry ORDER BY id")).all()
    assert [r.action for r in rows] == ["user.login_failed", "user.login", "user.password_set"]
    everything = caplog.text + str(rows)
    assert not any(x in everything for x in ("bí mật", PASSWORD, "dễ nhớ", link, raw_client.cookies["studio"], "scrypt"))


def test_no_api_docs_pages(raw_client):
    assert [raw_client.get(p).status_code for p in ("/docs", "/redoc", "/openapi.json")] == [404] * 3


def test_health_needs_no_login_and_asks_the_database(raw_client):
    assert raw_client.get("/api/health").json() == {"status": "ok"}


def test_flood_of_logins_does_not_stall_everyone_else(raw_client, lan, session, monkeypatch):
    """Người lạ gửi dồn dập lệnh đăng nhập: BA đang làm việc không bị chậm theo, và người lạ được bảo đợi."""
    cookie = {"Cookie": f"studio={accounts.open_session(session, lan)}"}
    session.commit()
    gate, real = threading.Event(), hashlib.scrypt
    monkeypatch.setattr(hashlib, "scrypt", lambda *a, **kw: gate.wait(20) and real(*a, **kw))
    with concurrent.futures.ThreadPoolExecutor(70) as pool:
        try:
            flood = [pool.submit(login, raw_client, "sai", f"nguoi{i}@example.vn", f"10.0.0.{i}") for i in range(60)]
            time.sleep(1)
            assert pool.submit(raw_client.get, "/api/me", headers=cookie).result(5).status_code == 200
        finally:
            gate.set()
        answers = [f.result() for f in flood]
    assert {r.status_code for r in answers} == {401, 503}
    busy = next(r for r in answers if r.status_code == 503)
    assert busy.headers["retry-after"] and "thử lại" in busy.json()["detail"]


def test_being_told_to_wait_is_not_a_wrong_password(raw_client, lan, monkeypatch):
    def busy(*a):
        raise accounts.Busy

    with monkeypatch.context() as m:
        m.setattr(accounts, "verify_password", busy)
        assert [login(raw_client).status_code for _ in range(8)] == [503] * 8
    assert login(raw_client).status_code == 200


def test_session_closed_in_the_middle_of_a_request(login_as, session, engine):
    client = login_as("lan@example.vn")
    session.execute(sa.text("UPDATE identity.session SET last_seen_at = now() - interval '5 minutes'"))
    session.commit()
    with concurrent.futures.ThreadPoolExecutor() as pool, engine.connect() as c:
        t = c.begin()
        c.execute(sa.text("DELETE FROM identity.session"))
        asking = pool.submit(client.get, "/api/me")
        time.sleep(0.5)
        t.commit()
        assert asking.result().status_code == 401


def test_database_errors_do_not_show_values(database_url):
    engine = make_engine(database_url)
    with pytest.raises(sa.exc.IntegrityError) as e, engine.begin() as c:
        c.execute(sa.text('INSERT INTO identity."user" (id, email, password_hash) VALUES (gen_random_uuid(), :e, :h)'),
                  [{"e": "hoa@example.vn", "h": "scrypt$bi-mat"}] * 2)
    engine.dispose()
    assert "bi-mat" not in str(e.value)


# ---- bước hai ----

def test_password_alone_opens_nothing(two_step, lan):
    assert login(two_step).json()["next"] == "setup"
    half = {(m, p): two_step.request(m, p.replace("{", "").replace("}", "")).status_code for m, p in every_route(two_step.app)}
    reached = {k for k, code in half.items() if code != 401}
    assert reached <= {("POST", "/api/login"), ("POST", "/api/password"), ("GET", "/api/health"), ("GET", "/api/me"), ("POST", "/api/logout"), *FOR_SITES,
                       ("POST", "/api/second-step"), ("POST", "/api/second-step/setup")}


def test_install_then_enter_with_a_code(two_step, lan, session):
    login(two_step)
    secret = install(two_step)
    assert two_step.get("/api/businesses").status_code == 200
    other, step = two_step.other, int(time.time()) // 30
    assert login(other).json()["next"] == "code" and other.get("/api/businesses").status_code == 401
    assert other.post("/api/second-step/setup").status_code == 409  # không cài đè được
    assert other.post("/api/second-step", json={"code": code_at(secret, step)}).status_code == 422  # mã đã dùng
    assert other.post("/api/second-step", json={"code": code_at(secret, step + 1)}).status_code == 200
    assert other.get("/api/businesses").status_code == 200
    session.refresh(lan)
    assert secret not in lan.totp_sealed


def test_codes_cannot_be_guessed(two_step, lan):
    login(two_step)
    install(two_step)
    login(two_step.other)
    codes = [two_step.other.post("/api/second-step", json={"code": "000000"}).status_code for _ in range(6)]
    assert codes == [422] * 5 + [429]


def test_new_link_replaces_a_lost_phone(two_step, lan, session):
    login(two_step)
    install(two_step)
    token = accounts.issue_link(session, lan)
    session.commit()
    r = two_step.other.post("/api/password", json={"token": token, "password": PASSWORD + " mới"})
    assert r.json()["next"] == "setup" and two_step.get("/api/me").status_code == 401


def test_half_session_ends_soon(two_step, lan, session):
    login(two_step)
    session.execute(sa.text("UPDATE identity.session SET created_at = now() - interval '11 minutes'"))
    session.commit()
    assert two_step.get("/api/me").status_code == 401
