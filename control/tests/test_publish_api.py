import asyncio
import uuid

import pytest
import sqlalchemy as sa
from temporalio.client import Client

from control.provisioning import reconcile
from control.provisioning.starter import AlreadyRunning, BackupsUnavailable, TemporalStarter

PUBLISH = "/api/businesses/duc-anh/publish"
RETRY = "/api/businesses/duc-anh/retry"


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


def test_publish_running_409(client, set_status, business):
    set_status("running")
    r = client.post(PUBLISH)
    assert r.status_code == 409 and r.json()["detail"] == "Bản chạy đã được tạo"


def test_publish_from_error_409(client, set_status_error, business):
    set_status_error()
    r = client.post(PUBLISH)
    assert r.status_code == 409 and r.json()["detail"] == "Lần tạo trước bị lỗi, hãy bấm Thử lại"


def test_publish_unknown_business_404(client):
    assert client.post("/api/businesses/khong-co/publish").status_code == 404


def test_publish_needs_token(client, business):
    # client và raw_client là cùng một đối tượng; ghi đè header để gửi token sai
    assert client.post(PUBLISH, headers={"Authorization": "Bearer sai"}).status_code == 401
    assert client.post(RETRY, headers={"Authorization": "Bearer sai"}).status_code == 401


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

    for k, v in {"DATABASE_URL": database_url, "CONTROL_ADMIN_TOKEN": "t", "BOOTSTRAP_ADMIN_EMAIL": "a@b.vn",
                 "SIGNING_PRIVATE_KEY": signing_keys[0], "SIGNING_PUBLIC_KEYS": signing_keys[1],
                 "TEMPORAL_ADDRESS": "localhost:7233"}.items():
        monkeypatch.setenv(k, v)
    with TestClient(build_app()) as c:
        assert c.get("/api/catalog", headers={"Authorization": "Bearer t"}).status_code == 200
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
