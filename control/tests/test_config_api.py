"""Đổi con số qua Studio. Phần bản chạy trả lời sẵn; phần thật nằm ở services/engine/tests/test_config.py và tests/e2e."""
import pytest
import sqlalchemy as sa
from control.models import BusinessMember, User
from control.provisioning.starter import InstanceRefused

ONE = "/api/businesses/duc-anh"
CONFIG = ONE + "/config"
NUMBER = {"param": "self_approve_max", "label": "Mức chiết khấu tự duyệt", "default": 5, "value": 6, "version": 1, "units": []}
STATE = {"base": 1, "params": [NUMBER], "versions": [], "holidays": []}
CHANGE = {"changes": [{"param": "self_approve_max", "org_unit_id": None, "value": 7}], "reason": "Khuyến mãi", "base": 1}


@pytest.fixture
def running(client, business, set_instance, engine, starter):
    """Minh Phát đang chạy ở 0.5.0."""
    revision = client.get(ONE + "/design").json()["revision"]
    assert client.post(ONE + "/design/example", json={"revision": revision}).status_code == 200
    client.post(ONE + "/publish")
    with engine.begin() as c:
        c.execute(sa.text("UPDATE design.deployment SET result = 'accepted v1'"))
    set_instance(status="running", operation=None, bundle_version="0.5.0")
    starter.answers = dict.fromkeys(["config.state", "config.propose", "config.decide", "config.holidays"], STATE)


@pytest.fixture
def colleague(login_as, session):
    """Một tài khoản đã đặt mật khẩu; `join` cho tham gia doanh nghiệp."""

    def make(email="binh@example.vn", join=True, **rights):
        browser = login_as(email)
        user = session.scalars(sa.select(User).where(User.email == email)).one()
        user.password_hash = "x"
        if join:
            business_id = session.execute(sa.text("SELECT id FROM registry.business")).scalar_one()
            session.add(BusinessMember(user_id=user.id, business_id=business_id, **{"can_operate": True, **rights}))
        session.commit()
        return browser

    return make


def test_numbers_come_from_the_instance(client, running, starter):
    got = client.get(CONFIG).json()
    assert (got["available"], got["reason"], got["state"]) == (True, None, STATE)
    assert starter.asked == [("config.state", {})]


def test_two_accounts_change_a_number(client, running, starter, colleague, engine):
    other = colleague()
    assert client.post(CONFIG, json=CHANGE).status_code == 200
    assert other.post(CONFIG + "/2/decision", json={"approve": True}).status_code == 200
    (first, sent), (second, said) = starter.asked
    assert (first, sent["by"], sent["others"], sent["changes"][0]["value"]) == ("config.propose", "admin@example.vn", True, 7)
    assert (second, said) == ("config.decide", {"by": "binh@example.vn", "no": 2, "approve": True, "note": ""})
    with engine.connect() as c:
        kept = c.execute(sa.text("SELECT actor, action, data::text FROM audit.entry WHERE action LIKE 'config%' ORDER BY id")).all()
    assert [k[:2] for k in kept] == [("admin@example.vn", "config.proposed"), ("binh@example.vn", "config.decide")]
    assert "7" not in kept[0][2]  # con số chỉ nằm ở bản chạy


@pytest.mark.parametrize("rights, counted", [({}, True), ({"can_operate": False}, False), ({"join": False}, False)])
def test_who_counts_as_another_person(client, running, colleague, rights, counted):
    colleague(**rights)
    assert client.get(CONFIG).json()["others"] is counted


def test_account_without_a_password_does_not_count(client, running, colleague, engine):
    colleague()
    with engine.begin() as c:
        c.execute(sa.text("UPDATE identity.\"user\" SET password_hash = NULL"))
    assert client.get(CONFIG).json()["others"] is False


def test_refusal_is_shown(client, running, starter):
    starter.fail_with(InstanceRefused("Mức tự duyệt phải nhỏ hơn mức Trưởng phòng duyệt.", asked_wrong=True))
    r = client.post(CONFIG, json=CHANGE)
    assert (r.status_code, r.json()["detail"]) == (409, "Mức tự duyệt phải nhỏ hơn mức Trưởng phòng duyệt.")
    starter.fail_with(InstanceRefused("Không gọi được bản chạy"))
    assert client.post(CONFIG, json=CHANGE).status_code == 503
    assert client.get(CONFIG).json() == {"available": False, "reason": "Không gọi được bản chạy", "others": False, "held": [], "state": None}


@pytest.mark.parametrize("columns, why", [({"bundle_version": "0.4.0"}, "Nâng cấp"), ({"status": "paused"}, "tạm dừng"), ({"operation": "upgrade"}, "thao tác khác")])
def test_old_instance_is_told_to_upgrade(client, running, set_instance, starter, columns, why):
    set_instance(**columns)
    assert why in client.get(CONFIG).json()["reason"]
    assert client.post(CONFIG, json=CHANGE).status_code == 409 and starter.asked == []


def test_people_without_the_right_only_look(client, running, colleague, starter):
    lan = colleague("lan@example.vn", can_operate=False)
    assert lan.get(CONFIG).status_code == 200
    assert lan.post(CONFIG, json=CHANGE).status_code == 403
    assert colleague("ngoai@example.vn", join=False).get(CONFIG).status_code == 404


def test_new_default_that_will_not_apply(client, running):
    assert client.get(CONFIG).json()["held"] == []
    doc = client.get(ONE + "/design/file").json()
    doc["params"]["self_approve_max"]["default"] = 7
    client.put(ONE + "/design/file", json={"revision": client.get(ONE + "/design").json()["revision"], "doc": doc})
    assert client.get(CONFIG).json()["held"] == ["Mức chiết khấu tự duyệt"]


@pytest.mark.parametrize("change", [{"changes": []}, {"reason": ""}, {"changes": [{"param": "x", "value": [1]}]}, {"effective_at": "2027-01-01T00:00:00"}])
def test_wrong_request(client, running, starter, change):
    assert client.post(CONFIG, json=CHANGE | change).status_code == 422 and starter.asked == []


def test_types_are_kept(client, running, starter):
    """7 không thành 7.0, "08:00" không thành số, false không thành 0."""
    values = [7, 7.5, "08:00", False, None]
    client.post(CONFIG, json=CHANGE | {"changes": [{"param": f"p{i}", "value": v} for i, v in enumerate(values)]})
    sent = [c["value"] for c in starter.asked[0][1]["changes"]]
    assert sent == values and [type(v) for v in sent] == [type(v) for v in values]


# ---- nạp file

PLACE = {"system_id": "sys_5", "entity": "receivable"}


def test_files_come_from_the_instance(client, running, starter, set_instance):
    starter.answers["files.state"] = [{"label": "Công nợ phải thu", "loads": []}]
    assert client.get(ONE + "/files").json() == {"available": True, "reason": None, "files": [{"label": "Công nợ phải thu", "loads": []}]}
    set_instance(bundle_version="0.4.0")
    assert "Nâng cấp" in client.get(ONE + "/files").json()["reason"]


def test_upload_link(client, running, starter, set_instance, engine):
    import hashlib

    set_instance(url="https://duc-anh.example.vn")
    starter.answers["upload.link"] = {"expires_at": "2026-12-30T10:15:00Z"}
    got = client.post(ONE + "/files/link", json=PLACE).json()
    url, token = got["url"].split("#")
    assert url == "https://duc-anh.example.vn/nap-file.html" and len(token) > 40
    [(command, args)] = starter.asked
    assert command == "upload.link" and args == {**PLACE, "by": "admin@example.vn", "token_hash": hashlib.sha256(token.encode()).hexdigest()}
    with engine.connect() as c:
        kept = c.execute(sa.text("SELECT data::text FROM audit.entry WHERE action = 'file.link'")).scalar_one()
    assert token not in kept and "receivable" in kept


def test_upload_link_needs_the_right(client, running, colleague, starter):
    assert colleague("lan@example.vn", can_operate=False).post(ONE + "/files/link", json=PLACE).status_code == 403
    assert starter.asked == []


def test_schedule_comes_from_the_instance(client, running, starter, set_instance):
    starter.answers["schedule.state"] = {"duties": [], "past": []}
    assert client.get(ONE + "/schedule").json() == {"available": True, "reason": None, "state": {"duties": [], "past": []}}
    set_instance(bundle_version="0.4.0")
    assert "Nâng cấp" in client.get(ONE + "/schedule").json()["reason"]


INVITE = {"email": " Thu@example.vn ", "name": " Chị Thu "}


def test_invite_the_business_admin(client, running, starter, set_instance, engine):
    import hashlib

    assert "Nâng cấp" in client.post(ONE + "/admin-link", json=INVITE).json()["detail"]
    set_instance(url="https://duc-anh.example.vn", bundle_version="0.6.0")
    starter.answers["admin.invite"] = {"hours": 72}
    got = client.post(ONE + "/admin-link", json=INVITE).json()
    page, token = got["link"].rsplit("/", 1)
    assert page == "https://duc-anh.example.vn/#/dat-mat-khau" and got["hours"] == 72
    assert starter.asked == [("admin.invite", {"by": "admin@example.vn", "email": "thu@example.vn", "name": "Chị Thu", "token_hash": hashlib.sha256(token.encode()).hexdigest()})]
    with engine.connect() as c:
        assert token not in c.execute(sa.text("SELECT data::text FROM audit.entry WHERE action = 'instance.admin_invited'")).scalar_one()


def test_invite_needs_the_right(client, running, colleague, starter, set_instance):
    set_instance(bundle_version="0.6.0")
    assert colleague("lan@example.vn", can_operate=False).post(ONE + "/admin-link", json=INVITE).status_code == 403
    assert client.post(ONE + "/admin-link", json=INVITE | {"name": "a\nb"}).status_code == 422
    assert starter.asked == []
