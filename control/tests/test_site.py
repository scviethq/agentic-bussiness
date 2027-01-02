"""Server của khách: lệnh cài, sổ việc, và đường từ worker qua api tới trạm thật (Docker thì giả)."""
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import sqlalchemy as sa
from deploy_driver.base import BackupInfo, DriverError, InstanceSpec, RestoreRefused, Untouched
from fastapi.testclient import TestClient
from release_signing import generate_keypair, sign
from site_agent.agent import Agent
from site_agent.site import Site

from control.drivers.site import Desk, SiteDriver
from control.models import Errand, Server
from control.provisioning import reconcile
from control.provisioning.activities import ProvisionActivities
from control.servers import make_driver

from .test_provision_activities import FakeInstanceHttp

SITE = {"address": "https://erp.duc-anh.vn", "in_vietnam": True}
ONE = "/api/businesses/duc-anh"


class FakeCompose:
    """Docker trên server của khách."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.fail: Exception | None = None

    def _did(self, *call):
        self.calls.append(call)
        if self.fail:
            raise self.fail

    def create(self, spec, compose):
        self._did("create", spec, compose)

    def status(self, project):
        return "running"

    def stop(self, project):
        self._did("stop", project)

    def destroy(self, project, *, remove_data):
        self._did("destroy", project, remove_data)

    def backup(self, project, label, keep=None):
        self._did("backup", project, label, keep)
        return f"20270102T010203Z-{label}.sql.gz"

    def list_backups(self, project):
        return [BackupInfo("20270102T010203Z.sql.gz", 12)]

    def restore(self, project, name):
        self._did("restore", project, name)


@pytest.fixture
def site_business(client, create_business):
    return create_business(site=SITE)


def install(client) -> str:
    """Mã cài trong lệnh cài."""
    r = client.post(f"{ONE}/site/install")
    assert r.status_code == 201, r.text
    return r.json()["command"].split()[-1]


@pytest.fixture
def joined(client, site_business):
    client.app.state.site_wait_seconds = 0.2
    r = TestClient(client.app).post("/api/site/join", json={"code": install(client)})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def compose():
    return FakeCompose()


@pytest.fixture
def remote(session, joined):
    return FakeInstanceHttp(str(session.execute(sa.text("SELECT id FROM registry.instance")).scalar_one()))


@pytest.fixture
def agent(client, joined, compose, remote, tmp_path):
    """Trạm thật, đang chạy vòng lặp của nó."""
    site = Site(studio="https://studio", server=joined["server"], token=joined["token"], address=joined["address"],
                image_prefix=joined["image_prefix"], release_public_keys=tuple(joined["release_public_keys"]), recovery_recipient="age1x")
    studio = TestClient(client.app, headers={"Authorization": f"Bearer {joined['token']}"})
    workspace = httpx.Client(transport=httpx.MockTransport(remote.handler), base_url="http://workspace")
    a = Agent(tmp_path, site, compose, studio, workspace, lambda: {"version": "0.19.0", "disk_free_gb": 40.5})
    loop = threading.Thread(target=a.run)
    loop.start()
    until = time.monotonic() + 5
    while not client.get(ONE).json()["instance"]["site"]["connected"]:
        assert time.monotonic() < until
        time.sleep(0.05)
    yield a
    a.stop.set()
    loop.join(timeout=10)


@pytest.fixture
def desk(session_factory, joined, settings):
    return Desk(session_factory, joined["server"], settings.signing_private_key, take_seconds=0.6, lost_seconds=1)


@pytest.fixture
def driver(session_factory, joined, settings, session):
    return make_driver(session.get(Server, joined["server"]), settings, session_factory)


def waiting(session) -> int:
    session.rollback()
    return session.scalar(sa.select(sa.func.count()).select_from(Errand))


# ---- BA khai và lấy lệnh cài ----

def test_business_on_customer_server(client, site_business, session):
    inst = site_business["instance"]
    assert inst["server"] == "khach-duc-anh" and inst["site"] == {
        "address": "https://erp.duc-anh.vn", "joined": False, "connected": False, "seen_at": None,
        "agent": {"version": "", "disk_free_gb": None, "disk_total_gb": None, "memory_free_gb": None, "memory_total_gb": None,
                  "last_export_at": None, "export_problem": None}}
    assert [s["key"] for s in client.get("/api/servers").json()] == ["local"]  # không mời doanh nghiệp khác vào đây
    r = client.post("/api/businesses", json={"name": "B", "slug": "cai-khac", "business_types": ["wholesale"], "modules": ["sales"], "server": "khach-duc-anh"})
    assert r.status_code == 422


@pytest.mark.parametrize("site, said", [
    ({**SITE, "in_vietnam": False}, "phải đặt tại Việt Nam"),
    ({"address": "https://erp.duc-anh.vn"}, None),
    ({**SITE, "address": "http://erp.duc-anh.vn"}, "https://"),
    ({**SITE, "address": "https://erp.duc-anh.vn/a b"}, "https://"),
    ({**SITE, "address": "https://erp\n{ evil"}, "https://"),
])
def test_bad_site_is_refused(client, site, said):
    body = {"name": "A", "slug": "duc-anh", "business_types": ["wholesale"], "modules": ["sales"], "site": site}
    r = client.post("/api/businesses", json=body)
    if said:
        assert r.status_code == 422 and said in r.text
    else:
        assert r.status_code == 422  # quên khai nước cũng không được


def test_publish_waits_for_the_install(client, site_business, starter, session):
    r = client.post(f"{ONE}/publish")
    assert r.status_code == 409 and "Chưa cài" in r.json()["detail"]
    assert starter.started == [] and session.scalar(sa.text("SELECT count(*) FROM design.release")) == 0


def test_publish_says_when_the_server_is_offline(client, joined, starter, engine):
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.server SET seen_at = now() - interval '3 minutes' WHERE driver = 'site'"))
    r = client.post(f"{ONE}/publish")
    assert r.status_code == 409 and "không kết nối" in r.json()["detail"] and starter.started == []


def test_code_works_once_and_expires(client, site_business, engine):
    site = TestClient(client.app)
    old, code = install(client), install(client)
    assert site.post("/api/site/join", json={"code": old}).status_code == 403  # lấy lệnh mới thì mã cũ bỏ
    assert site.post("/api/site/join", json={"code": code}).status_code == 200
    assert site.post("/api/site/join", json={"code": code}).status_code == 403
    late = install(client)
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.server SET join_expires_at = now() WHERE driver = 'site'"))
    assert site.post("/api/site/join", json={"code": late}).status_code == 403


def test_secrets_are_only_kept_as_hashes(client, joined, engine):
    code = install(client)
    with engine.connect() as c:
        kept = " ".join(str(r) for t in ("registry.server", "audit.entry") for r in c.execute(sa.text(f"SELECT * FROM {t}")))
    assert joined["token"] not in kept and code not in kept


def test_joining_again_shuts_out_the_old_machine(client, joined):
    old = TestClient(client.app, headers={"Authorization": f"Bearer {joined['token']}"})
    assert old.post("/api/site/next", json={}).status_code == 204
    TestClient(client.app).post("/api/site/join", json={"code": install(client)}).raise_for_status()
    assert old.post("/api/site/next", json={}).status_code == 401


def test_new_address_reaches_the_link(client, joined, engine):
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.instance SET url = 'https://erp.duc-anh.vn'"))
    r = client.put(f"{ONE}/site/address", json={"address": "https://Erp.Moi.vn:8443/"})
    assert r.status_code == 200 and r.json()["address"] == "https://erp.moi.vn:8443"
    assert client.get(ONE).json()["instance"]["url"] == "https://erp.moi.vn:8443"


def test_install_script_is_filled_in(client, raw_client):
    text = raw_client.get("/api/site/install.sh").text
    assert "@@" not in text and "http://localhost:5173" in text and "agentic/site-agent:0.1.0" in text


def test_only_customer_servers_have_an_install_command(client, business):
    assert client.post(f"{ONE}/site/install").status_code == 409


# ---- sổ việc ----

def test_errand_goes_out_and_comes_back(driver, agent, compose, session):
    spec = InstanceSpec(project="biz-duc-anh-live", instance_id="i", business_name="Đức Anh", port=None, bundle_version="0.19.0",
                        release_public_keys=tuple(agent.site.release_public_keys))
    beats = []
    driver.create(spec, beat=lambda: beats.append(1))
    kind, sent, text = compose.calls[0]
    assert (kind, sent) == ("create", spec) and "services:" in text and beats
    assert driver.backup(spec.project, "nang-cap", keep="x") == "20270102T010203Z-nang-cap.sql.gz"
    assert driver.list_backups(spec.project) == [BackupInfo("20270102T010203Z.sql.gz", 12)]
    assert driver.status(spec.project) == "running"
    driver.stop(spec.project)
    driver.destroy(spec.project, remove_data=True)
    assert compose.calls[-1] == ("destroy", spec.project, True)
    assert waiting(session) == 0  # kết quả đọc xong là xóa


@pytest.mark.parametrize("error", [RestoreRefused("file hỏng", 2), Untouched("thiếu image"), DriverError("hỏng", 1)])
def test_kind_of_failure_survives_the_trip(driver, agent, compose, error):
    compose.fail = error
    with pytest.raises(DriverError) as e:
        driver.restore("biz-duc-anh-live", "x.sql.gz")
    assert (type(e.value), e.value.reason, e.value.code) == (type(error), error.reason, error.code)


def test_offline_server_is_reported_at_once(desk, engine, session):
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.server SET seen_at = now() - interval '3 minutes' WHERE driver = 'site'"))
    started = time.monotonic()
    with pytest.raises(DriverError, match="không kết nối"):
        desk.ask("status", {"project": "x"})
    assert time.monotonic() - started < 1 and waiting(session) == 0


@pytest.fixture
def seen(engine, joined):
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.server SET seen_at = now() WHERE driver = 'site'"))


def test_errand_nobody_takes_is_withdrawn(desk, seen, session):
    with pytest.raises(DriverError, match="không nhận việc"):
        desk.ask("status", {"project": "x"})
    assert waiting(session) == 0


def test_server_lost_midway(desk, seen, client, joined, session):
    site = TestClient(client.app, headers={"Authorization": f"Bearer {joined['token']}"})
    client.app.state.site_wait_seconds = 5
    taken = []
    t = threading.Thread(target=lambda: taken.append(site.post("/api/site/next", json={}).json()))
    t.start()
    with pytest.raises(DriverError, match="giữa chừng"):
        desk.ask("stop", {"project": "x"})
    t.join()
    late = site.post(f"/api/site/errands/{taken[0]['payload']['errand']}/result", json={"value": None})
    assert late.status_code == 404 and waiting(session) == 0


def test_one_server_cannot_touch_another(client, joined, create_business, session_factory, seen):
    create_business(slug="minh-tam", name="Minh Tâm", site={**SITE, "address": "https://erp.minh-tam.vn"})
    code = client.post("/api/businesses/minh-tam/site/install").json()["command"].split()[-1]
    other = TestClient(client.app).post("/api/site/join", json={"code": code}).json()
    site = TestClient(client.app, headers={"Authorization": f"Bearer {other['token']}"})
    errand = uuid.uuid4()
    with session_factory.begin() as s:
        s.add(Errand(id=errand, server_key=joined["server"], signed={}, taken_at=datetime.now(UTC)))
    assert site.post("/api/site/next", json={}).status_code == 204
    for path, body in (("beat", None), ("result", {"value": 1})):
        assert site.post(f"/api/site/errands/{errand}/{path}", json=body).status_code == 404


def test_abandoned_errands_are_swept(session_factory, joined, starter, session):
    with session_factory.begin() as s:
        s.add(Errand(server_key=joined["server"], signed={}, created_at=datetime.now(UTC) - timedelta(days=2)))
    reconcile.run_once(session_factory, starter)
    assert waiting(session) == 0


def test_forged_errand_is_refused_by_the_agent(agent, compose, session_factory, joined, session):
    """Chiếm được CSDL của Studio mà không có khóa ký thì vẫn không ra lệnh được cho server của khách."""
    private, _ = generate_keypair()
    errand = uuid.uuid4()
    payload = {"errand": str(errand), "server": joined["server"], "kind": "destroy", "issued_at": datetime.now(UTC).isoformat(),
               "args": {"project": "biz-duc-anh-live", "remove_data": True}}
    with session_factory.begin() as s:
        s.add(Errand(id=errand, server_key=joined["server"], signed=sign(payload, private).model_dump()))
    until = time.monotonic() + 5
    while (result := session.scalar(sa.select(Errand.result).where(Errand.id == errand))) is None:
        assert time.monotonic() < until
        session.rollback()
        time.sleep(0.05)
    assert "chữ ký" in result["error"]["reason"] and compose.calls == []


# ---- cả đường cấp phát ----

def test_provisioning_steps_go_through_the_agent(client, agent, compose, remote, session_factory, settings, session):
    remote.engine = "ok"
    assert client.post(f"{ONE}/publish").status_code == 202
    iid = remote.instance_id
    acts = ProvisionActivities(session_factory, lambda server: make_driver(server, settings, session_factory), settings)
    assert acts.reserve_endpoint(iid) == "https://erp.duc-anh.vn"
    SiteDriver.create(make_driver(session.get(Server, "khach-duc-anh"), settings, session_factory),
                      InstanceSpec("biz-duc-anh-live", iid, "x", None, "0.1.0", tuple(settings.signing_public_keys)))
    acts.wait_healthy(iid)
    assert acts.push_release(iid) == 1 and remote.received[0]["payload"]["instance_id"] == iid
    assert acts.ask_instance(iid, "trial", {"x": 1})["body"] == {"status": "done", "lines": []}


def test_agent_facts_reach_the_page(client, agent):
    site = client.get(ONE).json()["instance"]["site"]
    assert site["joined"] and site["connected"] and site["agent"]["version"] == "0.19.0" and site["agent"]["disk_free_gb"] == 40.5
