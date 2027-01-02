import concurrent.futures
import threading
import time
import uuid

import pytest
import sqlalchemy as sa

from control import accounts
from control.models import BusinessMember, PasswordLink, User

from .conftest import ORIGIN, every_route

LAN, MINH = "lan@example.vn", "minh@example.vn"
BUSINESS = {"name": "Công ty Thử Lan", "slug": "thu-lan", "business_types": ["wholesale"], "modules": ["sales"]}
NAME = {"confirm_name": BUSINESS["name"]}
UNKNOWN = {"detail": "Không có doanh nghiệp này"}

# Việc -> (ai làm được, thân lệnh). Đường vào mới phải thêm vào đây, không thì test_every_route_is_declared hỏng.
ONE = "/api/businesses/{slug}"
RIGHTS = {
    ("POST", "/api/login"): ("open", {"email": LAN, "password": "sai"}),
    ("POST", "/api/password"): ("open", {"token": "sai", "password": "x"}),
    ("GET", "/api/health"): ("open", None),
    ("GET", "/api/me"): ("user", None),
    ("POST", "/api/logout"): ("user", None),
    ("POST", "/api/second-step/setup"): ("user", None),  # chưa bật bước hai: 409
    ("POST", "/api/second-step"): ("user", {"code": "000000"}),
    ("GET", "/api/catalog"): ("user", None),
    ("GET", "/api/catalog/design"): ("user", None),
    ("GET", "/api/servers"): ("user", None),
    ("GET", "/api/templates"): ("user", None),
    ("GET", "/api/assistant"): ("user", None),
    ("PUT", "/api/assistant/key"): ("admin", {"key": "x"}),
    ("PUT", "/api/assistant/provider"): ("admin", {"provider": "openai"}),
    ("DELETE", "/api/assistant/key"): ("admin", None),
    ("GET", ONE + "/assist"): ("member", None),
    ("POST", ONE + "/assist"): ("member", {"question": "đổi"}),
    ("POST", ONE + "/assist/{turn_id}/accept"): ("member own", None),
    ("POST", ONE + "/assist/{turn_id}/drop"): ("member own", None),
    ("GET", "/api/businesses"): ("user", None),
    ("GET", "/api/watch"): ("user", None),
    ("POST", ONE + "/key"): ("member", None),
    ("POST", "/api/businesses"): ("user", BUSINESS | {"slug": "cai-khac"}),
    ("GET", ONE): ("member", None),
    ("GET", ONE + "/design"): ("member", None),
    ("GET", ONE + "/design/file"): ("member", None),
    ("GET", ONE + "/design/doc"): ("member", None),
    ("GET", ONE + "/design/preview/{view_id}"): ("member", None),
    ("GET", ONE + "/design/tests"): ("member", None),
    ("POST", ONE + "/design/rule-trial"): ("member", {"rule": {}, "input": {}, "facts": {}}),
    ("POST", ONE + "/design/flow-check"): ("member", {"workflow_id": "wf_thu", "workflow": {}}),
    ("POST", ONE + "/design/flow-trial"): ("member", {"workflow": {}}),
    ("PATCH", ONE + "/design/items"): ("member", {"edits": [{"section": "org_units", "key": "x"}]}),
    ("PUT", ONE + "/design/file"): ("member", {"revision": 1, "doc": {}}),
    ("POST", ONE + "/design/example"): ("member", {"revision": 1}),
    ("GET", ONE + "/template"): ("member", None),
    ("PUT", ONE + "/template"): ("member", {"revision": 1, "key": "ban-le"}),
    ("POST", ONE + "/template/reset"): ("member", {"revision": 1, "parts": [{"section": "rules", "key": "x"}]}),
    ("POST", ONE + "/template/upgrade"): ("member", {"revision": 1, "version": 2}),
    ("GET", ONE + "/releases/{version}/file"): ("member", None),
    ("POST", ONE + "/publish"): ("member", None),
    ("GET", ONE + "/trial"): ("member", None),
    ("POST", ONE + "/trial"): ("member", {"workflow_id": "wf_spend", "values": {}}),
    ("GET", ONE + "/config"): ("member", None),
    ("POST", ONE + "/config"): ("member", {"changes": [{"param": "x", "value": 1}], "reason": "x", "base": 0}),
    ("POST", ONE + "/config/holidays"): ("member", {"days": {}, "reason": "x", "base": 0}),
    ("POST", ONE + "/config/{no}/decision"): ("member", {"approve": True}),
    ("GET", ONE + "/files"): ("member", None),
    ("GET", ONE + "/schedule"): ("member", None),
    ("POST", ONE + "/files/link"): ("member", {"system_id": "sys_1", "entity": "receivable"}),
    ("POST", ONE + "/admin-link"): ("member", {"email": "thu@example.vn", "name": "Thu"}),
    ("POST", ONE + "/retry"): ("member", None),
    ("POST", ONE + "/pause"): ("member", None),
    ("POST", ONE + "/resume"): ("member", None),
    ("POST", ONE + "/upgrade"): ("member", None),
    ("POST", ONE + "/remove"): ("member", NAME),
    ("POST", ONE + "/rebuild"): ("member", None),
    ("GET", ONE + "/backups"): ("member", None),
    ("POST", ONE + "/restore"): ("member", NAME | {"backup": "20261229T010203Z.sql.gz"}),
    ("GET", ONE + "/members"): ("member", None),
    ("PATCH", ONE + "/members"): ("member", {"add": [LAN]}),
    ("POST", ONE + "/purge"): ("member admin", NAME),
    ("POST", ONE + "/site/install"): ("member", None),  # doanh nghiệp này không ở server của khách: 409
    ("PUT", ONE + "/site/address"): ("member", {"address": "https://a.vn"}),
    ("GET", "/api/site/install.sh"): ("script", None),
    ("POST", "/api/site/join"): ("open", {"code": "sai"}),
    ("POST", "/api/site/next"): ("agent", {}),  # chỉ trạm có khóa; đăng nhập Studio cũng không vào được
    ("POST", "/api/site/errands/{errand_id}/beat"): ("agent", None),
    ("POST", "/api/site/errands/{errand_id}/result"): ("agent", {}),
    ("POST", "/api/upgrades"): ("admin", None),
    ("GET", "/api/users"): ("admin", None),
    ("POST", "/api/users"): ("admin", {"email": "moi@example.vn", "name": "Mới", "is_admin": False}),
    ("POST", "/api/users/{user_id}/link"): ("admin", None),
    ("PATCH", "/api/users/{user_id}"): ("admin", {"active": True}),
}
REFUSED = {  # (ai làm được) -> mã trả về cho người ngoài, BA không tham gia, BA tham gia; None là được làm
    "open": (None, None, None),
    "script": (None, None, None),
    "user": (401, None, None),
    "member": (401, 404, None),
    "member own": (401, 404, None),  # vào được doanh nghiệp, nhưng chỉ thấy thứ của chính mình
    "member admin": (401, 404, 403),
    "admin": (401, 403, 403),
}


@pytest.fixture
def lan(login_as):
    return login_as(LAN)


@pytest.fixture
def minh(login_as):
    return login_as(MINH)


@pytest.fixture
def shop(lan):
    r = lan.post("/api/businesses", json=BUSINESS)
    assert r.status_code == 201, r.text
    return "/api/businesses/thu-lan"


def user_id(session, email):
    return session.scalars(sa.select(User.id).where(User.email == email)).one()


def test_every_route_is_declared(raw_client):
    assert set(every_route(raw_client.app)) == set(RIGHTS)


@pytest.mark.parametrize("route", RIGHTS, ids=" ".join)
def test_table_of_rights(route, raw_client, client, lan, minh, shop, session):
    method, path = route
    who, body = RIGHTS[route]
    if "{version}" in path:
        assert client.post(shop + "/publish").status_code == 202
    if "{view_id}" in path:
        assert client.post(shop + "/design/example", json={"revision": 1}).status_code == 200
    if who == "agent":
        path = path.format(errand_id=uuid.uuid4())
        assert all(b.request(method, path, json=body).status_code == 401 for b in (raw_client, minh, lan, client))
        return
    path = path.format(slug="thu-lan", view_id="view_my_kpi", user_id=user_id(session, MINH), version=1, no=1, turn_id=uuid.uuid4())
    for browser, refused in zip((raw_client, minh, lan, client), (*REFUSED[who], None), strict=True):
        r = browser.request(method, path, json=body)
        if refused:
            assert r.status_code == refused, r.text
            assert refused != 404 or r.json() == UNKNOWN
        elif who == "member own":
            assert r.status_code == 404 and r.json() != UNKNOWN
        elif who == "script":
            assert r.text.startswith("#!/bin/sh")
        elif who == "open":
            assert r.json().get("detail") != "Hãy đăng nhập"
        else:
            assert r.status_code not in {401, 403, 404}, r.text


def test_ba_sees_only_own_businesses(client, lan, minh, shop):
    assert minh.get("/api/businesses").json() == []
    assert minh.get(shop).json() == minh.get("/api/businesses/khong-co").json() == UNKNOWN
    assert [b["slug"] for b in lan.get("/api/businesses").json()] == ["thu-lan"]
    assert [b["slug"] for b in client.get("/api/businesses").json()] == ["thu-lan"]


def test_wrong_name_does_not_reveal_the_business(minh, shop):
    r = minh.post(shop + "/remove", json={"confirm_name": "đoán bừa"})
    assert (r.status_code, r.json()) == (404, UNKNOWN)


def test_only_admin_is_offered_purge(client, lan, shop):
    assert lan.get(shop).json()["can_purge"] is False
    assert client.get(shop).json()["can_purge"] is True


def test_added_member_can_work_and_removed_member_cannot(lan, minh, shop, starter):
    r = lan.patch(shop + "/members", json={"add": [LAN, " MINH@example.vn ", MINH]})
    assert r.status_code == 200
    assert r.json() == [{"email": LAN, "name": "Lan"}, {"email": MINH, "name": "Minh"}]
    assert minh.get(shop + "/members").json() == r.json()
    assert minh.post(shop + "/publish").status_code == 202 and len(starter.started) == 1
    assert minh.patch(shop + "/members", json={"remove": [MINH]}).status_code == 200  # tự rời đi
    assert minh.get(shop).status_code == 404


def test_cannot_remove_everyone(lan, shop):
    r = lan.patch(shop + "/members", json={"remove": [LAN]})
    assert r.status_code == 422 and r.json()["detail"] == "Phải còn ít nhất một người tham gia"
    assert len(lan.get(shop + "/members").json()) == 1


def test_unknown_member_is_named_and_nothing_changes(lan, minh, shop):
    r = lan.patch(shop + "/members", json={"add": [MINH, "la@example.vn"]})
    assert r.status_code == 422 and "la@example.vn" in r.json()["detail"] and MINH not in r.json()["detail"]
    assert [m["email"] for m in lan.get(shop + "/members").json()] == [LAN]


@pytest.mark.parametrize("right, allowed", [("can_edit", set()), ("can_publish", {"publish"}), ("can_operate", {"pause", "trial"})])
def test_each_right_opens_only_its_own_work(lan, shop, session, right, allowed):
    session.execute(sa.update(BusinessMember).values(can_edit=False, can_publish=False, can_operate=False))
    session.execute(sa.update(BusinessMember).values({right: True}))
    session.commit()
    assert lan.get(shop).status_code == 200
    body = {"workflow_id": "wf_spend", "values": {}}
    edit = lan.patch(f"{shop}/design/items", json={"edits": [{"section": "org_units", "key": "ou_x"}]})
    assert edit.status_code == (200 if right == "can_edit" else 403)
    assert {w for w in ("publish", "pause", "trial") if lan.post(f"{shop}/{w}", json=body).status_code != 403} == allowed


def test_changing_members_keeps_the_rights_others_had(lan, minh, shop, session):
    lan.patch(shop + "/members", json={"add": [MINH]})
    session.execute(sa.update(BusinessMember).where(BusinessMember.user_id == user_id(session, MINH))
                    .values(can_publish=False))
    session.commit()
    lan.patch(shop + "/members", json={"add": [MINH]})
    assert minh.post(shop + "/publish").status_code == 403


def test_old_page_does_not_bring_back_someone_removed(lan, minh, login_as, shop):
    """Minh mở trang lúc Hoa còn tham gia. Lan bỏ Hoa, rồi Minh thêm Nam từ trang cũ đó."""
    hoa = login_as("hoa@example.vn")
    login_as("nam@example.vn")
    lan.patch(shop + "/members", json={"add": [MINH, "hoa@example.vn"]})
    lan.patch(shop + "/members", json={"remove": ["hoa@example.vn"]})
    r = minh.patch(shop + "/members", json={"add": ["nam@example.vn"]})
    assert [m["email"] for m in r.json()] == [LAN, MINH, "nam@example.vn"]
    assert hoa.get(shop).status_code == 404


def test_member_removed_while_waiting_cannot_add_themselves_back(lan, minh, shop, engine):
    lan.patch(shop + "/members", json={"add": [MINH]})
    with concurrent.futures.ThreadPoolExecutor() as pool, engine.connect() as c:
        t = c.begin()
        c.execute(sa.text("SELECT 1 FROM registry.business FOR UPDATE"))
        waiting = pool.submit(lambda: minh.patch(shop + "/members", json={"add": [MINH]}))
        time.sleep(0.5)
        c.execute(sa.text('DELETE FROM identity.business_member WHERE user_id = (SELECT id FROM identity."user" WHERE email = :e)'),
                  {"e": MINH})
        t.commit()
        assert waiting.result().status_code == 404
    assert minh.get(shop).status_code == 404


# ---- tài khoản ----

def test_admin_creates_an_account_and_the_link_works(client, raw_client):
    r = client.post("/api/users", json={"email": " Hoa@Example.vn", "name": " Hoa ", "is_admin": False})
    assert r.status_code == 201
    user, link = r.json()["user"], r.json()["link"]
    assert user | {"id": 0} == {"id": 0, "email": "hoa@example.vn", "name": "Hoa", "is_admin": False, "active": True,
                                "has_password": False}
    start = ORIGIN + "/#/dat-mat-khau/"
    assert link.startswith(start)
    done = raw_client.post("/api/password", json={"token": link.removeprefix(start), "password": "một câu dài dễ nhớ"})
    assert done.status_code == 200
    assert [u["has_password"] for u in client.get("/api/users").json() if u["email"] == "hoa@example.vn"] == [True]


@pytest.mark.parametrize("bad", [{"email": "khong phai"}, {"name": "  "}, {"name": "a\nb"}, {"name": "x" * 121}])
def test_bad_account_refused(client, bad):
    assert client.post("/api/users", json={"email": LAN, "name": "Lan", "is_admin": False} | bad).status_code == 422


def test_same_email_twice(client, lan):
    r = client.post("/api/users", json={"email": LAN.upper(), "name": "Lan", "is_admin": True})
    assert r.status_code == 409 and r.json()["detail"] == "Email này đã có tài khoản"
    assert lan.get("/api/me").json()["is_admin"] is False


def test_new_link_replaces_the_old_one(client, lan, raw_client, session):
    url = f"/api/users/{user_id(session, LAN)}/link"
    old, new = (client.post(url).json()["link"].rpartition("/")[2] for _ in range(2))
    body = {"password": "một câu dài dễ nhớ"}
    assert raw_client.post("/api/password", json=body | {"token": old}).status_code == 410
    assert raw_client.post("/api/password", json=body | {"token": new}).status_code == 200


def test_disabled_user_is_out_at_once(client, lan, session):
    url = f"/api/users/{user_id(session, LAN)}"
    assert lan.get("/api/me").status_code == 200
    client.post(url + "/link")
    r = client.patch(url, json={"active": False})
    assert r.status_code == 200 and r.json()["active"] is False
    assert lan.get("/api/me").status_code == 401
    assert client.post(url + "/link").status_code == 409
    assert client.patch(url, json={"active": True}).json()["active"] is True
    assert lan.get("/api/me").status_code == 401  # mở khóa không làm sống lại phiên cũ hay đường dẫn cũ
    assert session.scalars(sa.select(PasswordLink)).all() == []


def test_last_admin_cannot_be_disabled(client, lan, session):
    r = client.patch(f"/api/users/{user_id(session, 'admin@example.vn')}", json={"active": False})
    assert r.status_code == 409 and "quản trị" in r.json()["detail"]
    assert client.get("/api/me").status_code == 200


def test_two_admins_cannot_lock_each_other_out(client, login_as, session):
    other = login_as("hai@example.vn", admin=True)
    ids = [user_id(session, e) for e in ("hai@example.vn", "admin@example.vn")]
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda x: x[0].patch(f"/api/users/{x[1]}", json={"active": False}), zip((client, other), ids)))
    assert session.scalar(sa.select(sa.func.count()).select_from(User).where(User.active, User.is_admin)) == 1


def test_locking_someone_who_is_setting_a_password_right_now(client, raw_client, lan, session, monkeypatch):
    user = session.scalars(sa.select(User).where(User.email == LAN)).one()
    token = accounts.issue_link(session, user)
    session.commit()
    hashing, real = threading.Event(), accounts.hash_password

    def slow(password):
        hashing.set()
        time.sleep(0.5)  # đủ để lệnh khóa kịp tới và phải chờ
        return real(password)

    monkeypatch.setattr(accounts, "hash_password", slow)
    with concurrent.futures.ThreadPoolExecutor() as pool:
        setting = pool.submit(raw_client.post, "/api/password", json={"token": token, "password": "một câu dài dễ nhớ"})
        assert hashing.wait(5)
        assert client.patch(f"/api/users/{user.id}", json={"active": False}).status_code == 200
        assert setting.result().status_code == 200  # xong trước khi bị khóa
    assert raw_client.get("/api/me").status_code == 401


def test_unknown_account(client):
    assert client.patch(f"/api/users/{uuid.uuid4()}", json={"active": False}).status_code == 404
    assert client.post(f"/api/users/{uuid.uuid4()}/link").status_code == 404


def test_audit_names_the_person(client, lan, minh, shop, session):
    lan.patch(shop + "/members", json={"add": [MINH]})
    lan.patch(shop + "/members", json={"add": [MINH], "remove": ["la@example.vn"]})  # không đổi gì: không ghi
    minh.post(shop + "/publish")
    link = client.post(f"/api/users/{user_id(session, LAN)}/link").json()["link"]
    client.patch(f"/api/users/{user_id(session, LAN)}", json={"active": False})
    client.patch(f"/api/users/{user_id(session, LAN)}", json={"active": True})
    rows = session.execute(sa.text("SELECT actor, action, data FROM audit.entry ORDER BY id")).all()
    assert [(r.actor, r.action) for r in rows] == [
        (LAN, "business.created"), (LAN, "business.members_changed"), (MINH, "business.published"),
        ("admin@example.vn", "user.link_issued"), ("admin@example.vn", "user.disabled"), ("admin@example.vn", "user.enabled")]
    assert rows[1].data == {"added": [MINH], "removed": []} and rows[3].data == {"email": LAN}
    assert link.rpartition("/")[2] not in str(rows)
    assert session.scalar(sa.text("SELECT created_by FROM design.release")) == MINH


def test_cli_disable_also_kills_links(session, database_url, monkeypatch, lan):
    from control.users import main

    monkeypatch.setenv("DATABASE_URL", database_url)
    accounts.issue_link(session, session.scalars(sa.select(User).where(User.email == LAN)).one())
    session.commit()
    assert main(["disable", LAN]) == 0
    assert session.scalar(sa.select(sa.func.count()).select_from(PasswordLink)) == 0
