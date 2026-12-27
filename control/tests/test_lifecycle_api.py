import pytest
import sqlalchemy as sa

from control.provisioning.starter import AlreadyRunning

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
