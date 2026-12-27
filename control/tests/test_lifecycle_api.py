import pytest
import sqlalchemy as sa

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
