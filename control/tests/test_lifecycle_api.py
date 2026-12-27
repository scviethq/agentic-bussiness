import unicodedata
from datetime import UTC, datetime, timedelta, timezone

import pytest
import sqlalchemy as sa

from control.lifecycle_api import same_name
from control.operations import is_newer
from control.provisioning.starter import AlreadyRunning, BackupsUnavailable

BASE = "/api/businesses/duc-anh"
ALL = {"draft", "provisioning", "running", "upgrading", "paused", "removed", "error"}


def audit_actions(session):
    return session.execute(sa.text("SELECT action FROM audit.entry ORDER BY id")).scalars().all()


def refused(allowed: set[str]):
    return pytest.mark.parametrize("status", sorted(ALL - allowed))


@pytest.mark.parametrize("operation,before,during", [("pause", "running", "running"),
                                                     ("resume", "paused", "provisioning")])
def test_pause_and_resume_start_the_workflow(client, set_status, starter, session, instance_id, operation, before, during):
    set_status(before)
    r = client.post(f"{BASE}/{operation}")
    assert r.status_code == 202
    assert (r.json()["instance"]["status"], r.json()["instance"]["operation"]) == (during, operation)
    assert starter.started == [(instance_id, operation)]
    assert audit_actions(session)[-1] == f"instance.{operation}_requested"


@refused({"running"})
def test_pause_only_from_running_409(client, set_status, starter, status):
    set_status(status)
    assert client.post(f"{BASE}/pause").status_code == 409 and starter.started == []


@refused({"paused"})
def test_resume_only_from_paused_409(client, set_status, starter, status):
    set_status(status)
    assert client.post(f"{BASE}/resume").status_code == 409 and starter.started == []


def test_second_operation_409(client, set_status, starter):
    set_status("running")
    client.post(f"{BASE}/pause")
    r = client.post(f"{BASE}/pause")
    assert r.status_code == 409 and r.json()["detail"] == "Đang có thao tác khác trên bản chạy này"
    assert len(starter.started) == 1


@pytest.mark.parametrize("path", ["pause", "resume"])
def test_needs_token_and_a_known_business(client, path):
    assert client.post(f"/api/businesses/khong-co/{path}").status_code == 404
    assert client.post(f"{BASE}/{path}", headers={"Authorization": "Bearer sai"}).status_code == 401


# ---- nâng cấp ----

@pytest.fixture
def latest(client):
    """Trung tâm vừa có phiên bản 0.2.0."""
    client.app.state.settings = client.app.state.settings.model_copy(update={"bundle_version": "0.2.0"})


def test_upgrade_targets_latest(client, set_status, starter, instance_id, latest, session):
    set_status("running")
    r = client.post(f"{BASE}/upgrade")
    assert r.status_code == 202 and r.json()["instance"]["status"] == "upgrading"
    assert starter.started == [(instance_id, "upgrade")]
    assert session.execute(sa.text("SELECT operation_args FROM registry.instance")).scalar_one() == {"target": "0.2.0"}


def test_upgrade_when_already_latest_409(client, set_status, starter):
    set_status("running")
    r = client.post(f"{BASE}/upgrade")
    assert r.status_code == 409 and r.json()["detail"] == "Đang ở bản mới nhất"
    inst = client.get(BASE).json()["instance"]
    assert (inst["status"], inst["operation"]) == ("running", None) and starter.started == []


def test_never_goes_back_to_an_older_version(client, set_instance, starter, latest):
    """Trung tâm khởi động lại mà quên BUNDLE_VERSION: không được mời "nâng cấp" xuống bản cũ."""
    set_instance(status="running", bundle_version="0.10.0")
    r = client.post(f"{BASE}/upgrade")
    assert r.status_code == 409 and r.json()["detail"] == "Bản đang chạy 0.10.0 mới hơn bản của trung tâm 0.2.0"
    assert client.post("/api/upgrades").status_code == 409 and starter.started == starter.fleets == []
    assert client.get(BASE).json()["instance"]["upgrade_available"] is False


@pytest.mark.parametrize("target,current,newer", [
    ("0.2.0", "0.1.0", True), ("0.10.0", "0.9.0", True), ("0.1.0", "0.1.0", False), ("0.1.0", "0.2.0", False),
    ("1.0", "1.0.0", False), ("next", "test", True), ("test", "test", False)])
def test_is_newer(target, current, newer):
    assert is_newer(target, current) is newer


@refused({"running"})
def test_upgrade_only_from_running_409(client, set_status, starter, latest, status):
    set_status(status)
    assert client.post(f"{BASE}/upgrade").status_code == 409 and starter.started == []


@pytest.fixture
def four_businesses(client, create_business, engine):
    """a và b cần nâng; c đang tạm dừng; d đang có thao tác."""
    for slug, status, operation in (("aaa", "running", None), ("bbb", "running", None), ("ccc", "paused", None),
                                    ("ddd", "running", "pause")):
        create_business(slug=slug)
        with engine.begin() as c:
            c.execute(sa.text("UPDATE registry.instance SET status = :s, operation = :o WHERE business_id = "
                              "(SELECT id FROM registry.business WHERE slug = :g)"),
                      {"s": status, "o": operation, "g": slug})


def test_upgrade_all_lists_ready_instances_canary_first(client, starter, four_businesses, latest):
    r = client.post("/api/upgrades")
    assert r.status_code == 202 and r.json() == {"target": "0.2.0", "slugs": ["aaa", "bbb"]}
    assert starter.fleets == [(["aaa", "bbb"], "0.2.0")]


def test_upgrade_all_with_nothing_to_do_409(client, starter, four_businesses):
    r = client.post("/api/upgrades")
    assert r.status_code == 409 and starter.fleets == []


def test_upgrade_all_twice_409(client, starter, four_businesses, latest):
    starter.fail_with(AlreadyRunning())
    r = client.post("/api/upgrades")
    assert r.status_code == 409 and r.json()["detail"] == "Đang có một đợt nâng cấp chạy dở"


def test_upgrade_all_without_temporal_503(client, starter, four_businesses, latest):
    starter.fail_with(ConnectionError("x"))
    assert client.post("/api/upgrades").status_code == 503


@pytest.mark.parametrize("ever_ran,version", [(False, "0.2.0"), (True, "0.1.0")])
def test_retry_version(client, engine, set_status, latest, starter, ever_ran, version):
    """Chưa từng chạy được thì thử lại bằng bản mới nhất, nếu không sẽ kẹt mãi ở bản hỏng. Đã chạy rồi thì giữ bản cũ."""
    client.post(f"{BASE}/publish")
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.instance SET bundle_version = '0.1.0'"))
        if ever_ran:
            c.execute(sa.text("UPDATE design.deployment SET result = 'accepted v1'"))
    set_status("error")
    assert client.post(f"{BASE}/retry").json()["instance"]["bundle_version"] == version


# ---- gỡ, dựng lại, xóa hẳn ----

NAME = {"confirm_name": "Công ty Đức Anh"}


def columns(engine, names):
    with engine.connect() as c:
        return tuple(c.execute(sa.text(f"SELECT {names} FROM registry.instance")).one())


@pytest.fixture
def removed(set_instance):
    def make(days_ago):
        set_instance(status="removed", removed_at=datetime.now(UTC) - timedelta(days=days_ago))

    return make


def test_confirm_name_accepts_nfd_and_spaces():  # Điểm soát 7
    typed = unicodedata.normalize("NFD", "Công ty Đức Anh") + " "
    assert typed != "Công ty Đức Anh" and same_name(typed, "Công ty Đức Anh")
    assert not same_name("Công ty Duc Anh", "Công ty Đức Anh") and not same_name("", "Công ty Đức Anh")


@pytest.mark.parametrize("status", ["running", "paused", "error"])
def test_remove_starts_the_workflow(client, set_status, starter, instance_id, status):
    set_status(status)
    r = client.post(f"{BASE}/remove", json=NAME)
    assert r.status_code == 202
    assert (r.json()["instance"]["status"], r.json()["instance"]["operation"]) == (status, "remove")
    assert starter.started == [(instance_id, "remove")]


@pytest.mark.parametrize("path,status", [("remove", "running"), ("purge", "removed")])
@pytest.mark.parametrize("body,code", [({"confirm_name": "Công ty khác"}, 422), ({}, 422)])
def test_wrong_name_422(client, set_status, removed, starter, path, status, body, code):
    removed(31) if status == "removed" else set_status(status)
    r = client.post(f"{BASE}/{path}", json=body)
    assert r.status_code == code and starter.started == []
    if body:
        assert r.json()["detail"] == "Tên gõ lại không khớp"


def test_remove_draft_needs_no_workflow(client, business, starter, engine):
    r = client.post(f"{BASE}/remove", json=NAME)
    assert r.status_code == 202 and r.json()["instance"]["status"] == "removed" and starter.started == []
    assert r.json()["instance"]["removed_at"] and columns(engine, "operation") == (None,)
    # Chưa có bản phát hành: dựng lại là về bản nháp.
    r = client.post(f"{BASE}/rebuild")
    assert r.status_code == 202 and r.json()["instance"]["status"] == "draft" and starter.started == []
    assert columns(engine, "removed_at, purged_at") == (None, None)


def test_rebuild_published(client, business, removed, starter, instance_id, engine, latest):
    client.post(f"{BASE}/publish")
    starter.started.clear()
    removed(14)
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.instance SET operation = NULL, bundle_version = '0.1.0'"))
    r = client.post(f"{BASE}/rebuild").json()["instance"]
    assert (r["status"], r["operation"], r["removed_at"]) == ("provisioning", "provision", None)
    assert r["bundle_version"] == "0.1.0"  # dữ liệu còn: giữ đúng phiên bản đã chạy, muốn mới hơn thì Nâng cấp
    assert starter.started == [(instance_id, "provision")]


def test_rebuild_after_purge_uses_latest(client, business, removed, engine, latest):
    client.post(f"{BASE}/publish")
    removed(40)
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.instance SET operation = NULL, bundle_version = '0.1.0', purged_at = now()"))
    r = client.post(f"{BASE}/rebuild").json()["instance"]
    assert (r["bundle_version"], r["purged_at"]) == ("0.2.0", None)


def test_retry_after_purge_and_rebuild_can_leave_a_bad_version(client, business, removed, engine, set_status, latest):
    client.post(f"{BASE}/publish")
    removed(40)
    with engine.begin() as c:
        c.execute(sa.text("UPDATE design.deployment SET result = 'accepted v1'"))
        c.execute(sa.text("UPDATE registry.instance SET operation = NULL, purged_at = now()"))
    client.post(f"{BASE}/rebuild")
    set_status("error")
    client.app.state.settings = client.app.state.settings.model_copy(update={"bundle_version": "0.2.1"})
    assert client.post(f"{BASE}/retry").json()["instance"]["bundle_version"] == "0.2.1"


def test_purge_before_30_days_409(client, removed, starter, engine):
    removed(29)
    r = client.post(f"{BASE}/purge", json=NAME)
    due = (columns(engine, "removed_at")[0] + timedelta(days=30)).astimezone(timezone(timedelta(hours=7)))
    assert r.status_code == 409 and f"{due:%d/%m/%Y}" in r.json()["detail"] and starter.started == []
    inst = client.get(BASE).json()["instance"]
    assert datetime.fromisoformat(inst["purge_after"]) == due and inst["operation"] is None


def test_purge_after_30_days(client, removed, starter, instance_id):
    removed(31)
    assert client.post(f"{BASE}/purge", json=NAME).status_code == 202
    assert starter.started == [(instance_id, "purge")]


def test_purge_twice_409(client, removed, set_instance, starter):
    removed(31)
    set_instance(purged_at=datetime.now(UTC))
    r = client.post(f"{BASE}/purge", json=NAME)
    assert r.status_code == 409 and r.json()["detail"] == "Dữ liệu đã được xóa hẳn rồi" and starter.started == []
    assert client.get(BASE).json()["instance"]["purge_after"] is None


@refused({"draft", "running", "paused", "error"})
def test_remove_refused_409(client, set_status, starter, status):
    set_status(status)
    assert client.post(f"{BASE}/remove", json=NAME).status_code == 409 and starter.started == []


@refused({"removed"})
def test_rebuild_and_purge_only_from_removed_409(client, set_status, starter, status):
    set_status(status)
    assert client.post(f"{BASE}/rebuild").status_code == 409
    assert client.post(f"{BASE}/purge", json=NAME).status_code == 409 and starter.started == []


def test_slug_of_removed_business_is_never_reused(client, removed, create_business):
    removed(400)
    r = client.post("/api/businesses", json={"name": "Công ty khác", "slug": "duc-anh", "business_types": ["retail"],
                                             "modules": ["sales"]})
    assert r.status_code == 409


# ---- bản sao lưu và khôi phục ----

def test_list_backups(client, set_status, starter, instance_id):
    set_status("running")
    starter.backups = [{"name": "20261227T100000Z-nang-cap.sql.gz", "size": 2048},
                       {"name": "20261226T190000Z.sql.gz", "size": 1024}]
    r = client.get(f"{BASE}/backups")
    assert r.status_code == 200 and r.json() == [
        {"name": "20261227T100000Z-nang-cap.sql.gz", "size": 2048, "taken_at": "2026-12-27T10:00:00Z",
         "label": "nang-cap"},
        {"name": "20261226T190000Z.sql.gz", "size": 1024, "taken_at": "2026-12-26T19:00:00Z", "label": None}]


@refused({"running", "error"})
def test_list_backups_of_a_stopped_instance_503(client, set_status, starter, status):
    set_status(status)
    r = client.get(f"{BASE}/backups")
    assert r.status_code == 503 and "không chạy" in r.json()["detail"]


def test_list_backups_failure_503(client, set_status, starter):
    set_status("running")
    starter.fail_with(BackupsUnavailable("hết giờ"))
    r = client.get(f"{BASE}/backups")
    assert r.status_code == 503 and r.json()["detail"] == "Chưa đọc được danh sách sao lưu. hết giờ"


RESTORE = {**NAME, "backup": "20261227T100000Z-nang-cap.sql.gz"}


@pytest.mark.parametrize("status", ["running", "error"])
def test_restore_starts_the_workflow(client, set_status, starter, instance_id, engine, status):
    set_status(status)
    r = client.post(f"{BASE}/restore", json=RESTORE)
    assert r.status_code == 202 and r.json()["instance"]["status"] == status
    assert starter.started == [(instance_id, "restore")]
    assert columns(engine, "operation_args") == ({"backup": RESTORE["backup"]},)


@pytest.mark.parametrize("body", [{"confirm_name": "khác"}, {"backup": "../x.sql.gz"}, {"backup": "a.sql.gz\n"}])
def test_restore_bad_input_422(client, set_status, starter, body):
    set_status("running")
    assert client.post(f"{BASE}/restore", json={**RESTORE, **body}).status_code == 422 and starter.started == []


@refused({"running", "error"})
def test_restore_refused_409(client, set_status, starter, status):
    set_status(status)
    assert client.post(f"{BASE}/restore", json=RESTORE).status_code == 409 and starter.started == []
