import asyncio
import uuid

import pytest
import sqlalchemy as sa
from core.checks import Finding
from temporalio.client import Client

from control import design_api
from control.provisioning import reconcile
from control.provisioning.starter import AlreadyRunning, BackupsUnavailable, InstanceRefused, TemporalStarter

PUBLISH = "/api/businesses/duc-anh/publish"
RETRY = "/api/businesses/duc-anh/retry"
DESIGN = "/api/businesses/duc-anh/design"


@pytest.fixture
def set_status_error(set_status):
    return lambda: set_status("error", "Cannot connect to the Docker daemon")


def count(engine, table):
    with engine.connect() as c:
        return c.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one()


def test_publish_sets_provisioning_and_starts_once(client, starter, instance_id, engine):
    r = client.post(PUBLISH)
    assert r.status_code == 202 and r.json()["instance"]["status"] == "provisioning"
    assert starter.started == [(instance_id, "provision")] and r.json()["release_version"] == 1
    with engine.connect() as c:
        rel = c.execute(sa.text("SELECT version, schema_version, draft_revision, created_by FROM design.release")).one()
        dep = c.execute(sa.text("SELECT seq, payload, signature FROM design.deployment")).one()
        actions = c.execute(sa.text("SELECT action FROM audit.entry ORDER BY id")).scalars().all()
    assert tuple(rel) == (1, "1.3", 1, "admin@example.vn")
    assert dep.seq == 1 and dep.payload["seq"] == 1 and dep.payload["instance_id"] == instance_id and dep.signature is None
    assert actions == ["business.created", "business.published"]


def test_second_publish_409(client, starter, business):  # Điểm soát 2
    client.post(PUBLISH)
    r = client.post(PUBLISH)
    assert r.status_code == 409 and r.json()["detail"] == "Đang có thao tác khác trên bản chạy này"
    assert len(starter.started) == 1


def test_retry_reuses_release(client, starter, set_status_error, engine, business):  # Điểm soát 7
    client.post(PUBLISH)
    for _ in range(3):
        set_status_error()
        r = client.post(RETRY)
        assert r.status_code == 202 and r.json()["instance"]["status_reason"] is None
        assert (r.json()["instance"]["status"], r.json()["instance"]["operation"]) == ("provisioning", "provision")
    assert client.get("/api/businesses/duc-anh").json()["release_version"] == 1
    assert count(engine, "design.release") == 1 and count(engine, "design.deployment") == 1
    assert len(starter.started) == 4
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM audit.entry WHERE action = 'instance.retried'")).scalar_one() == 3


@pytest.mark.parametrize("status", ["draft", "provisioning", "running"])
def test_retry_only_from_error_409(client, set_status, status, business):
    set_status(status)
    assert client.post(RETRY).status_code == 409


@pytest.fixture
def accept(engine, set_status):
    """Bản chạy đã nhận lần gửi gần nhất, thao tác đã xong."""
    def done(result="accepted v1", status="running"):
        with engine.begin() as c:
            c.execute(sa.text("UPDATE design.deployment SET result = :r WHERE seq = (SELECT max(seq) FROM design.deployment)"),
                      {"r": result})
        set_status(status)

    return done


@pytest.fixture
def running(client, business, starter, accept):
    client.post(PUBLISH)
    accept()
    starter.started.clear()


@pytest.fixture
def change_draft(client):
    """Đổi tên hệ thống trong bản nháp: một thay đổi nhỏ mà hợp lệ."""
    def change(name):
        doc, d = client.get(f"{DESIGN}/file").json(), client.get(DESIGN).json()
        doc["systems"]["sys_1"]["name"] = name
        assert client.put(f"{DESIGN}/file", json={"revision": d["revision"], "doc": doc}).status_code == 200

    return change


def sent(engine):
    with engine.connect() as c:
        return [tuple(r) for r in c.execute(sa.text(
            "SELECT d.seq, r.version, d.payload->'blueprint'->'systems'->'sys_1'->>'name' FROM design.deployment d "
            "JOIN design.release r ON r.id = d.release_id ORDER BY d.seq"))]


def test_publish_again_only_sends(client, starter, running, change_draft, instance_id, engine):
    change_draft("Kho mới")
    r = client.post(PUBLISH)
    assert r.status_code == 202 and starter.started == [(instance_id, "release")]
    b = r.json()
    assert (b["instance"]["status"], b["instance"]["operation"]) == ("running", "release")
    assert (b["release_version"], b["running_version"]) == (2, 1)
    assert sent(engine) == [(1, 1, "Phần mềm chính"), (2, 2, "Kho mới")]


def test_running_version_follows_what_was_accepted(client, running, change_draft, accept):
    change_draft("Kho mới")
    client.post(PUBLISH)
    accept("accepted v2")
    assert client.get("/api/businesses/duc-anh").json()["running_version"] == 2


def test_nothing_changed_is_refused(client, running, starter):
    r = client.post(PUBLISH)
    assert r.status_code == 409 and r.json()["detail"] == "Bản nháp giống bản đang chạy, không có gì để phát hành"
    assert starter.started == []


def test_same_draft_after_a_lost_send_is_sent_again(client, running, change_draft, set_status, engine):
    change_draft("Kho mới")
    client.post(PUBLISH)
    set_status("running", "Chưa gửi được bản 2")  # result vẫn trống: không biết bản chạy đã nhận chưa
    assert client.post(PUBLISH).status_code == 202
    assert sent(engine) == [(1, 1, "Phần mềm chính"), (2, 2, "Kho mới"), (3, 2, "Kho mới")]
    assert count(engine, "design.release") == 2


def test_blocking_error_cannot_be_published(client, business, starter, engine):
    client.post(f"{DESIGN}/example", json={"revision": 1})
    doc = client.get(f"{DESIGN}/file").json()
    doc["params"]["self_approve_max"]["default"] = 8
    client.put(f"{DESIGN}/file", json={"revision": 2, "doc": doc})
    r = client.post(PUBLISH)
    assert r.status_code == 422 and r.json()["detail"]["message"] == "Bản thiết kế còn 3 lỗi phải sửa"
    found = r.json()["detail"]["findings"]
    assert {f["code"] for f in found} == {"K25"} and "Kịch bản “Chiết khấu 8%: Trưởng phòng duyệt”" in found[0]["message"]
    assert starter.started == [] and count(engine, "design.release") == 0
    assert client.get("/api/businesses/duc-anh").json()["instance"]["operation"] is None


def test_old_version_again(client, running, change_draft, accept, starter, engine):
    change_draft("Kho mới")
    client.post(PUBLISH)
    accept("accepted v2")
    r = client.post(PUBLISH, json={"version": 1, "reason": "Bản mới tính sai"})
    assert r.status_code == 202 and r.json()["release_version"] == 2 and starter.started[-1][1] == "release"
    assert sent(engine)[-1] == (3, 1, "Phần mềm chính") and count(engine, "design.release") == 2
    accept("accepted v1")
    assert client.get("/api/businesses/duc-anh").json()["running_version"] == 1
    got = client.get(DESIGN).json()
    assert got["changes"] == [{"section": "systems", "name": "Kho mới", "kind": "changed", "more": 0,
                               "details": [{"where": "Tên", "before": "Phần mềm chính", "after": "Kho mới"}]}]
    assert [(r["version"], r["reason"]) for r in got["releases"]] == [(2, None), (1, "Bản mới tính sai")]


def test_old_version_that_is_running_or_unknown(client, running):
    r = client.post(PUBLISH, json={"version": 1, "reason": "Bản mới tính sai"})
    assert r.status_code == 409 and r.json()["detail"] == "Bản 1 đang chạy"
    assert client.post(PUBLISH, json={"version": 9, "reason": "Bản mới tính sai"}).status_code == 404


def test_old_version_that_once_ran_is_not_checked_again(client, running, change_draft, accept, engine, monkeypatch):
    """Bộ kiểm tra mới chặt hơn không được khóa đường quay về bản đã từng chạy tốt."""
    change_draft("Kho mới")
    client.post(PUBLISH)
    accept("accepted v2")
    monkeypatch.setattr(design_api, "check", lambda doc, catalog: [Finding("K99", "luật mới", True)])
    assert client.post(PUBLISH).status_code in (409, 422)
    assert client.post(PUBLISH, json={"version": 1, "reason": "Bản mới tính sai"}).status_code == 202
    with engine.connect() as c:
        flags = c.execute(sa.text("SELECT payload->'accepted_before' FROM design.deployment ORDER BY seq")).scalars().all()
    assert flags == [None, None, True]


@pytest.mark.parametrize("status, said", [("paused", "Hãy bấm Chạy lại trước"), ("removed", "Hãy bấm Dựng lại trước")])
def test_publish_when_nothing_is_up(client, running, change_draft, set_status, status, said):
    change_draft("Kho mới")
    set_status(status)
    r = client.post(PUBLISH)
    assert r.status_code == 409 and r.json()["detail"] == said


def test_publish_from_error_uses_the_new_draft(client, business, change_draft, starter, accept, instance_id, engine):
    client.post(PUBLISH)
    accept("rejected 422: hỏng", status="error")
    change_draft("Kho mới")
    r = client.post(PUBLISH)
    assert r.status_code == 202 and starter.started[-1] == (instance_id, "provision")
    assert r.json()["instance"]["status"] == "provisioning" and r.json()["running_version"] is None
    assert sent(engine)[-1] == (2, 2, "Kho mới")


def test_publish_unknown_business_404(client):
    assert client.post("/api/businesses/khong-co/publish").status_code == 404


def test_publish_needs_login(raw_client, business):
    assert raw_client.post(PUBLISH).status_code == raw_client.post(RETRY).status_code == 401


def test_starter_down_then_reconcile_recovers(client, starter, session_factory, age_instance, instance_id):  # Điểm soát 6
    starter.fail_with(ConnectionError("temporal down"))
    r = client.post(PUBLISH)
    assert r.status_code == 202 and r.json()["instance"]["status"] == "provisioning"
    starter.fail_with(None)
    assert reconcile.run_once(session_factory, starter) == 0  # chưa quá 60 giây
    age_instance(seconds=61)
    assert reconcile.run_once(session_factory, starter) == 1 and starter.started == [(instance_id, "provision")]


def test_reconcile_ignores_already_running(client, starter, session_factory, age_instance):
    client.post(PUBLISH)
    age_instance(seconds=61)
    starter.fail_with(AlreadyRunning())
    assert reconcile.run_once(session_factory, starter) == 0


def test_reconcile_survives_starter_errors(client, starter, session_factory, age_instance):
    client.post(PUBLISH)
    age_instance(seconds=61)
    starter.fail_with(ConnectionError("temporal down"))
    assert reconcile.run_once(session_factory, starter) == 0


async def test_temporal_starter_raises_already_running():
    client = await Client.connect("localhost:7233")
    starter = TemporalStarter(client)
    instance_id = f"test-{uuid.uuid4()}"
    await asyncio.to_thread(starter.start, instance_id, "provision")
    try:
        with pytest.raises(AlreadyRunning):
            await asyncio.to_thread(starter.start, instance_id, "provision")
    finally:
        await client.get_workflow_handle(f"op-{instance_id}").terminate("test xong")


def test_build_app_connects_temporal(monkeypatch, settings, database_url, signing_keys):
    from fastapi.testclient import TestClient

    from control.api import build_app

    for k, v in {"DATABASE_URL": database_url, "STUDIO_ORIGIN": "https://studio.example.vn",
                 "SIGNING_PRIVATE_KEY": signing_keys[0], "SIGNING_PUBLIC_KEYS": signing_keys[1],
                 "TEMPORAL_ADDRESS": "localhost:7233"}.items():
        monkeypatch.setenv(k, v)
    with TestClient(build_app()) as c:
        assert c.get("/api/health").json() == {"status": "ok"}
        assert isinstance(c.app.state.starter, TemporalStarter)


async def test_temporal_starter_allows_one_fleet_at_a_time():
    client = await Client.connect("localhost:7233")
    starter = TemporalStarter(client, fleet_id=f"test-fleet-{uuid.uuid4()}")
    await asyncio.to_thread(starter.start_fleet, ["aaa"], "0.2.0")
    try:
        with pytest.raises(AlreadyRunning):
            await asyncio.to_thread(starter.start_fleet, ["aaa"], "0.2.0")
    finally:
        await client.get_workflow_handle(starter.fleet_id).terminate("test xong")


async def test_temporal_starter_gives_up_listing_when_no_worker_answers():
    client = await Client.connect("localhost:7233")
    starter = TemporalStarter(client, task_queue=f"khong-ai-nghe-{uuid.uuid4()}")
    starter.LIST_TIMEOUT_SECONDS = 1
    with pytest.raises(BackupsUnavailable):
        await asyncio.to_thread(starter.list_backups, "inst-1")


async def test_temporal_starter_gives_up_a_trial_when_no_worker_answers():
    client = await Client.connect("localhost:7233")
    starter = TemporalStarter(client, task_queue=f"khong-ai-nghe-{uuid.uuid4()}")
    starter.LIST_TIMEOUT_SECONDS = 1
    with pytest.raises(InstanceRefused, match="không trả lời"):
        await asyncio.to_thread(starter.ask, "inst-1", "trial", {})


def test_draft_changed_by_someone_else_is_not_published(client, running, change_draft, starter, engine):
    """Người bấm đang nhìn bản nháp cũ: không được gửi đi thứ họ chưa thấy."""
    seen = client.get(DESIGN).json()["revision"]
    change_draft("Của người khác")
    r = client.post(PUBLISH, json={"revision": seen})
    assert r.status_code == 409 and r.json()["detail"] == (
        "Bản nháp vừa có người sửa. Hãy xem lại các khác biệt rồi bấm Phát hành lần nữa")
    assert starter.started == [] and count(engine, "design.release") == 1
    assert client.post(PUBLISH, json={"revision": seen + 1}).status_code == 202


@pytest.fixture
def lost(client, running, change_draft, set_status, starter):
    """Bản 2 gửi đi mà không có câu trả lời: không biết bản chạy đã nhận chưa."""
    change_draft("Kho mới")
    client.post(PUBLISH)
    set_status("running", "Chưa gửi được bản 2")
    starter.started.clear()


def test_a_lost_send_is_shown_until_something_is_accepted(client, lost, accept):
    assert client.get(DESIGN).json()["unanswered"] == 2
    accept("accepted v2")
    assert client.get(DESIGN).json()["unanswered"] is None


def test_a_rejected_send_is_not_unanswered(client, lost, accept):
    accept("rejected 422: x")
    assert client.get(DESIGN).json()["unanswered"] is None


def test_a_lost_send_can_be_called_off_with_the_running_version(client, lost, accept, engine):
    assert client.post(PUBLISH, json={"version": 1, "reason": "Bản mới tính sai"}).status_code == 202
    assert [x[:2] for x in sent(engine)] == [(1, 1), (2, 2), (3, 1)]
    accept("accepted v1")
    assert client.get(DESIGN).json()["unanswered"] is None
    assert client.post(PUBLISH, json={"version": 1, "reason": "Bản mới tính sai"}).status_code == 409


def test_a_lost_send_can_be_called_off_with_the_old_draft(client, lost, change_draft, engine):
    change_draft("Phần mềm chính")
    assert client.post(PUBLISH).status_code == 202
    assert [x[:2] for x in sent(engine)] == [(1, 1), (2, 2), (3, 1)] and count(engine, "design.release") == 2


def test_going_back_needs_a_reason(client, running):
    for reason in ({}, {"reason": "  "}):
        r = client.post(PUBLISH, json={"version": 1, **reason})
        assert r.status_code == 422 and "Hãy ghi lý do" in r.text
