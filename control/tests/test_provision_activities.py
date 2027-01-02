import json
import socket
import uuid
from dataclasses import replace
from datetime import datetime, timedelta

import httpx
import pytest
import sqlalchemy as sa
from release_signing import SignedRelease, generate_keypair, verify
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from deploy_driver.base import BackupInfo, DriverError, RestoreRefused
from control.models import Instance
from control.provisioning.activities import ProvisionActivities
from control.servers import make_driver


class FakeDriver:
    def __init__(self):
        self.specs = []
        self.create_error: Exception | None = None
        self.state = "missing"
        self.held_port: int | None = None
        self.beats_per_create = 2
        self.done: list[tuple] = []
        self.error: Exception | None = None

    def create(self, spec, beat=lambda: None):
        self.specs.append(spec)
        for _ in range(self.beats_per_create):
            beat()
        if self.create_error:
            raise self.create_error

    def status(self, project):
        return self.state

    def holds_port(self, project, port):
        return port == self.held_port

    def _record(self, beat, *call):
        beat()
        self.done.append(call)
        if self.error:
            raise self.error

    def backup(self, project, label, beat=lambda: None, keep=None):
        self._record(beat, "backup", project, label, keep)
        return f"20261227T100000Z-{label}.sql.gz"

    def restore(self, project, name, beat=lambda: None):
        self._record(beat, "restore", project, name)

    def list_backups(self, project):
        return [BackupInfo("20261227T100000Z.sql.gz", 5)]

    def stop(self, project, beat=lambda: None):
        self._record(beat, "stop", project)

    def destroy(self, project, *, remove_data, beat=lambda: None):
        self._record(beat, "destroy", project, remove_data)


class FakeInstanceHttp:
    """Đóng vai bản chạy: /api/health và /internal/release."""

    def __init__(self, instance_id: str):
        self.instance_id = instance_id
        self.readable = ["1.2", "1.3"]
        self.release_status = 200
        self.detail: str | dict = "bị từ chối"
        self.bundle_version = "0.1.0"
        self.database_known = True
        self.engine: str | None = None  # bản 0.3.0 trở về trước không có trường này
        self.received: list[dict] = []
        self.command = lambda request: httpx.Response(200, json={"status": "done", "lines": []})

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/health":
            return httpx.Response(200, json={"status": "ok", "instance_id": self.instance_id,
                                             "business_name": "x", "release_version": None,
                                             "blueprint_versions": self.readable,
                                             "bundle_version": self.bundle_version,
                                             "database_known": self.database_known,
                                             **({"engine": self.engine} if self.engine else {})})
        if request.url.path == "/internal/release":
            body = json.loads(request.content)
            self.received.append(body)
            if self.release_status != 200:
                return httpx.Response(self.release_status, json={"detail": self.detail})
            return httpx.Response(200, json={"version": body["payload"]["version"]})
        if request.url.path == "/internal/command":
            self.received.append(json.loads(request.content))
            return self.command(request)
        return httpx.Response(404)


@pytest.fixture
def published(client, create_business, session):
    create_business()
    assert client.post("/api/businesses/duc-anh/publish").status_code == 202
    return str(session.execute(sa.text("SELECT id FROM registry.instance")).scalar_one())


@pytest.fixture
def driver():
    return FakeDriver()


@pytest.fixture
def remote(published):
    return FakeInstanceHttp(published)


@pytest.fixture
def acts(session_factory, driver, settings, remote):
    return ProvisionActivities(session_factory, lambda server: driver, settings,
                               http=httpx.Client(transport=httpx.MockTransport(remote.handler)))


def instance_row(session, instance_id):
    session.expire_all()
    return session.execute(sa.text("SELECT status, status_reason, port, url FROM registry.instance WHERE id = :i"),
                           {"i": instance_id}).one()


def test_reserve_endpoint_stores_url(acts, published, session):
    url = acts.reserve_endpoint(published)
    status, _, port, stored = instance_row(session, published)
    assert url == stored == f"http://127.0.0.1:{port}" and 20000 <= port <= 20999


def test_reserve_endpoint_moves_when_port_taken_while_half_built(acts, published, driver):  # Điểm soát 9
    """db và api đã chạy nhưng web chưa lên vì port bị chiếm: Thử lại phải được port khác."""
    first = acts.reserve_endpoint(published)
    driver.state = "unhealthy"
    with socket.socket() as other:
        other.bind(("127.0.0.1", int(first.rsplit(":", 1)[1])))
        other.listen()
        assert acts.reserve_endpoint(published) != first


def test_reserve_endpoint_keeps_port_held_by_this_instance(acts, published, driver):
    first = acts.reserve_endpoint(published)
    port = int(first.rsplit(":", 1)[1])
    driver.state, driver.held_port = "running", port
    with socket.socket() as own_web:
        own_web.bind(("127.0.0.1", port))
        own_web.listen()
        assert acts.reserve_endpoint(published) == first


def test_resume_gets_new_port_when_taken(acts, published, session):  # Điểm soát 6
    first = acts.reserve_endpoint(published)
    session.execute(sa.text("UPDATE registry.instance SET status = 'provisioning', operation = 'resume'"))
    session.commit()
    with socket.socket() as other:
        other.bind(("127.0.0.1", int(first.rsplit(":", 1)[1])))
        other.listen()
        second = acts.reserve_endpoint(published)
    assert second != first and instance_row(session, published).url == second


@pytest.mark.parametrize("step,args,call,result", [
    ("backup_instance", ("tam-dung",), ("backup", "biz-duc-anh-live", "tam-dung", None), "20261227T100000Z-tam-dung.sql.gz"),
    ("backup_instance", ("khoi-phuc", "x.sql.gz"), ("backup", "biz-duc-anh-live", "khoi-phuc", "x.sql.gz"),
     "20261227T100000Z-khoi-phuc.sql.gz"),
    ("restore_instance", ("x.sql.gz",), ("restore", "biz-duc-anh-live", "x.sql.gz"), None),
    ("stop_instance", (), ("stop", "biz-duc-anh-live"), None),
    ("destroy_instance", (True,), ("destroy", "biz-duc-anh-live", True), None),
])
def test_driver_steps_beat_and_report_reason(acts, published, driver, step, args, call, result):
    beats = []
    env = ActivityEnvironment()
    env.on_heartbeat = lambda *d: beats.append(d)
    assert env.run(getattr(acts, step), published, *args) == result
    assert driver.done == [call] and beats
    driver.error = DriverError("đầy ổ đĩa")
    with pytest.raises(ApplicationError, match="đầy ổ đĩa"):
        env.run(getattr(acts, step), published, *args)


def test_refused_restore_is_told_apart(acts, published, driver):
    driver.error = RestoreRefused("file bị cắt cụt", 2)
    with pytest.raises(ApplicationError) as e:
        ActivityEnvironment().run(acts.restore_instance, published, "x.sql.gz")
    assert e.value.type == "RestoreRefused"


def test_list_backups(acts, published):
    assert acts.list_backups(published) == [{"name": "20261227T100000Z.sql.gz", "size": 5}]


def test_create_instance_builds_spec_without_secrets(acts, published, driver, settings, session):
    acts.reserve_endpoint(published)
    beats = []
    env = ActivityEnvironment()
    env.on_heartbeat = lambda *d: beats.append(d)
    env.run(acts.create_instance, published)
    (spec,) = driver.specs
    assert spec.project == "biz-duc-anh-live" and spec.instance_id == published
    assert spec.business_name == "Công ty Đức Anh" and spec.release_public_keys == tuple(settings.signing_public_keys)
    assert len(beats) == 2
    assert "password" not in repr(spec).lower()


def test_create_instance_maps_driver_error(acts, published, driver):
    acts.reserve_endpoint(published)
    driver.create_error = DriverError("Cannot connect to the Docker daemon")
    with pytest.raises(ApplicationError, match="Docker daemon"):
        ActivityEnvironment().run(acts.create_instance, published)


def test_wait_healthy_checks_instance_id(acts, published, remote):
    acts.reserve_endpoint(published)
    acts.wait_healthy(published)
    remote.instance_id = "khac"
    with pytest.raises(Exception):
        acts.wait_healthy(published)


def test_engine_down_is_not_healthy(acts, published, remote):
    acts.reserve_endpoint(published)
    remote.engine = "ok"
    acts.wait_healthy(published)
    acts.wait_version(published, "0.1.0")
    remote.engine = "down"
    for wait in (lambda: acts.wait_healthy(published), lambda: acts.wait_version(published, "0.1.0")):
        with pytest.raises(RuntimeError, match="[Bb]ộ máy"):
            wait()


def test_an_engine_that_stays_down_stops_the_wait(acts, published, remote):
    """Trang lên mà bộ máy không lên thì đơn không chạy: lùi về bản cũ sớm, không chờ hết 5 phút."""
    acts.reserve_endpoint(published)
    remote.engine = "down"
    env = ActivityEnvironment()
    for waited, given_up in ((60, False), (121, True)):
        env.info = replace(env.info, scheduled_time=env.info.started_time - timedelta(seconds=waited))
        with pytest.raises((RuntimeError, ApplicationError), match="[Bb]ộ máy") as e:
            env.run(acts.wait_version, published, "0.1.0")
        assert getattr(e.value, "non_retryable", False) is given_up


def test_create_instance_at_another_version(acts, published, driver):
    acts.reserve_endpoint(published)
    ActivityEnvironment().run(acts.create_instance, published, "0.2.0")
    assert driver.specs[0].bundle_version == "0.2.0"


@pytest.mark.parametrize("wrong", [{"bundle_version": "0.1.0"}, {"instance_id": "khac"}])
def test_wait_version_waits_for_the_right_software(acts, published, remote, wrong):
    acts.reserve_endpoint(published)
    remote.bundle_version = "0.2.0"
    acts.wait_version(published, "0.2.0")
    for k, v in wrong.items():
        setattr(remote, k, v)
    with pytest.raises(RuntimeError):
        acts.wait_version(published, "0.2.0")


def test_wait_version_refuses_software_that_cannot_read_the_release(acts, published, remote):
    acts.reserve_endpoint(published)
    remote.bundle_version, remote.readable = "0.2.0", ["1.2"]
    with pytest.raises(ApplicationError, match="schema") as e:
        acts.wait_version(published, "0.2.0")
    assert e.value.non_retryable


def test_wait_version_refuses_software_that_does_not_know_the_database(acts, published, remote):
    """Bản mới bỏ mất một migration đã chạy: nó bỏ qua luôn migration của mình mà vẫn trả lời "ok"."""
    acts.reserve_endpoint(published)
    remote.bundle_version, remote.database_known = "0.2.1", False
    with pytest.raises(ApplicationError, match="CSDL") as e:
        acts.wait_version(published, "0.2.1")
    assert e.value.non_retryable
    acts.wait_version(published, "0.2.1", True)  # đang lùi bản thì chuyện này là bình thường


@pytest.mark.parametrize("state", ["unhealthy", "stopped", "missing"])
def test_check_running_needs_every_service(acts, published, driver, state):
    acts.reserve_endpoint(published)
    driver.state = "running"
    acts.check_running(published)
    driver.state = state  # trang vẫn trả lời nhưng dịch vụ sao lưu đã chết: vẫn phải coi là lỗi
    with pytest.raises(RuntimeError):
        acts.check_running(published)
    assert acts.instance_state(published) == state


def test_check_running_asks_the_page_when_the_server_cannot_be_asked(acts, published, driver, remote):
    """Đường tới Coolify đứt không có nghĩa là bản chạy của khách hỏng."""
    acts.reserve_endpoint(published)

    def unreachable(project):
        raise DriverError("Không gọi được Coolify")

    driver.status = unreachable
    acts.check_running(published)
    remote.instance_id = "ban-khac"
    with pytest.raises(RuntimeError):
        acts.check_running(published)


def test_mark_adds_to_the_current_operation_only(acts, published, session):
    set_columns(session, operation="restore")
    session.execute(sa.text("""UPDATE registry.instance SET operation_args = '{"backup": "x"}'"""))
    session.commit()
    acts.mark(published, "restore", {"restored": True})
    acts.mark(published, "pause", {"la": 1})
    assert acts.load_operation(published, "restore")["args"] == {"backup": "x", "restored": True}


def set_columns(session, **columns):
    session.execute(sa.text("UPDATE registry.instance SET " + ", ".join(f"{k} = :{k}" for k in columns)), columns)
    session.commit()


def test_begin_upgrade_takes_the_instance_once(acts, published, session):
    set_columns(session, status="running", operation=None)
    assert acts.begin_upgrade("duc-anh", "0.2.0") == published
    assert acts.begin_upgrade("duc-anh", "0.2.0") == published  # activity chạy lại sau khi mất câu trả lời
    row = session.execute(sa.text("SELECT status, operation, operation_args FROM registry.instance")).one()
    assert tuple(row) == ("upgrading", "upgrade", {"target": "0.2.0"})


@pytest.mark.parametrize("columns", [{"status": "paused", "operation": None}, {"status": "running", "operation": "pause"},
                                     {"status": "running", "operation": None, "bundle_version": "0.2.0"},
                                     {"status": "running", "operation": None, "bundle_version": "0.10.0"}])
def test_begin_upgrade_passes_over(acts, published, session, columns):
    set_columns(session, **columns)
    assert acts.begin_upgrade("duc-anh", "0.2.0") is None


def test_note_writes_audit(acts, published, session):
    acts.note("fleet.stopped", {"stopped_at": "duc-anh"})
    assert session.execute(sa.text("SELECT action, data FROM audit.entry ORDER BY id DESC LIMIT 1")).one() == (
        "fleet.stopped", {"stopped_at": "duc-anh"})


def test_push_release_signs_once_and_reuses_signature(acts, published, remote, settings, session):
    acts.reserve_endpoint(published)
    assert acts.push_release(published) == 1
    assert acts.push_release(published) == 1
    first, second = remote.received
    assert first == second
    payload = verify(SignedRelease(**first), settings.signing_public_keys)
    assert payload["seq"] == 1 and payload["version"] == 1 and payload["instance_id"] == published
    assert payload["slug"] == "duc-anh" and payload["blueprint"]["business"]["name"] == "Công ty Đức Anh"
    sig, key_id, result, created_at = session.execute(sa.text(
        "SELECT signature, key_id, result, created_at FROM design.deployment")).one()
    assert (sig, key_id) == (first["signature"], first["key_id"]) and result
    assert datetime.fromisoformat(payload["issued_at"]) == created_at


def test_push_release_signs_again_when_old_key_retired(acts, published, remote, settings):
    acts.reserve_endpoint(published)
    remote.release_status = 503
    with pytest.raises(httpx.HTTPStatusError):
        acts.push_release(published)
    new_private, new_public = generate_keypair()
    acts.settings = settings.model_copy(update={"signing_private_key": new_private,
                                                "signing_public_keys": [new_public]})
    remote.release_status = 200
    assert acts.push_release(published) == 1
    first, second = remote.received
    assert verify(SignedRelease(**second), [new_public]) == first["payload"]


def test_push_release_refuses_unreadable_schema_version(acts, published, remote):
    acts.reserve_endpoint(published)
    remote.readable = ["1.2"]
    with pytest.raises(ApplicationError) as e:
        acts.push_release(published)
    assert e.value.non_retryable and remote.received == []


@pytest.mark.parametrize("status,retryable", [(401, False), (403, False), (409, False), (422, False), (503, True)])
def test_push_release_http_errors(acts, published, remote, status, retryable):
    acts.reserve_endpoint(published)
    remote.release_status = status
    with pytest.raises(Exception) as e:
        acts.push_release(published)
    assert (isinstance(e.value, ApplicationError) and e.value.non_retryable) is (not retryable)


def test_later_rejection_does_not_hide_that_it_ran(acts, published, remote, session):
    """"Thử lại" dựa vào đây để biết bản chạy đã có dữ liệu hay chưa."""
    acts.reserve_endpoint(published)
    acts.push_release(published)
    remote.release_status = 409
    with pytest.raises(ApplicationError):
        acts.push_release(published)
    assert session.execute(sa.text("SELECT result FROM design.deployment")).scalar_one() == "accepted v1"


def test_unknown_instance_is_non_retryable(acts):
    with pytest.raises(ApplicationError) as e:
        acts.reserve_endpoint(str(uuid.uuid4()))
    assert e.value.non_retryable


@pytest.fixture
def on_coolify(session, published):
    session.execute(sa.text("INSERT INTO registry.server (key, name, driver, country, image_prefix, base_domain) "
                            "VALUES ('vn-1', 'Hà Nội 1', 'coolify', 'VN', 'ghcr.io/example', 'chay.example.vn')"))
    session.execute(sa.text("UPDATE registry.instance SET server_key = 'vn-1'"))
    session.commit()
    return published


def test_coolify_instance_gets_domain_not_port(acts, on_coolify, driver, session):
    url = acts.reserve_endpoint(on_coolify)
    assert url == "https://duc-anh.chay.example.vn"
    row = instance_row(session, on_coolify)
    assert (row.port, row.url) == (None, url)
    ActivityEnvironment().run(acts.create_instance, on_coolify)
    assert (driver.specs[0].url, driver.specs[0].port, driver.specs[0].image_prefix) == (url, None, "ghcr.io/example")


def test_missing_token_is_a_clear_error(session_factory, settings, on_coolify, monkeypatch):
    monkeypatch.delenv("COOLIFY_TOKEN_VN_1", raising=False)
    acts = ProvisionActivities(session_factory, lambda server: make_driver(server, settings, session_factory), settings)
    with pytest.raises(ApplicationError, match="COOLIFY_TOKEN_VN_1"):
        ActivityEnvironment().run(acts.create_instance, on_coolify)


def test_rejected_release_is_never_resent(acts, published, remote, session):  # Điểm soát 5
    """Bản chạy từ chối bản 2: các lần Chạy lại, Khôi phục sau đó gửi lại bản 1."""
    acts.reserve_endpoint(published)
    acts.push_release(published)
    session.execute(sa.text("INSERT INTO design.deployment (id, instance_id, release_id, seq, payload) SELECT gen_random_uuid(), "
                            "instance_id, release_id, 2, payload || '{\"seq\": 2, \"version\": 2}' FROM design.deployment"))
    session.commit()
    remote.release_status = 422
    with pytest.raises(ApplicationError, match="từ chối"):
        acts.push_release(published)
    remote.release_status = 200
    assert acts.push_release(published) == 1 and remote.received[-1]["payload"]["seq"] == 1


def test_unreadable_release_is_not_sent_again(acts, published, remote, session):
    acts.reserve_endpoint(published)
    remote.readable = ["1.2"]
    with pytest.raises(ApplicationError, match="chỉ đọc được phiên bản schema 1.2"):
        acts.push_release(published)
    assert session.execute(sa.text("SELECT result FROM design.deployment")).scalar_one().startswith("rejected")


def test_unknown_signing_key_is_not_the_fault_of_the_design(acts, published, remote, session):
    """Vừa đổi khóa ký: bản chạy chưa biết khóa mới. Dựng lại container thì nó biết, và bản này phải gửi lại được."""
    acts.reserve_endpoint(published)
    remote.release_status = 401
    with pytest.raises(ApplicationError, match="Tạm dừng rồi Chạy lại") as e:
        acts.push_release(published)
    assert e.value.non_retryable and session.execute(sa.text("SELECT result FROM design.deployment")).scalar_one() is None
    remote.release_status = 200
    assert acts.push_release(published) == 1


def test_only_release_was_rejected(acts, published, remote):
    acts.reserve_endpoint(published)
    remote.release_status = 422
    with pytest.raises(ApplicationError, match="từ chối"):
        acts.push_release(published)
    with pytest.raises(ApplicationError, match="sửa bản thiết kế rồi phát hành lại") as e:
        acts.push_release(published)
    assert e.value.non_retryable


def test_refusal_reads_as_vietnamese(acts, published, remote):
    acts.reserve_endpoint(published)
    remote.release_status = 422
    remote.detail = {"message": "Bản thiết kế có 5 lỗi", "findings": [{"code": "K16", "message": f"lỗi {i}"} for i in range(5)]}
    with pytest.raises(ApplicationError) as e:
        acts.push_release(published)
    assert e.value.message == "Bản chạy từ chối: Bản thiết kế có 5 lỗi (K16 lỗi 0; K16 lỗi 1; K16 lỗi 2; …)"


def test_refusal_by_older_software_says_what_to_do(acts, published, remote, session_factory):
    acts.reserve_endpoint(published)
    with session_factory() as s:
        s.get(Instance, published).bundle_version = "0.0.1"
        s.commit()
    acts.settings.bundle_version = "0.6.0"
    remote.release_status = 422
    with pytest.raises(ApplicationError, match="phiên bản 0.0.1, hãy bấm Nâng cấp"):
        acts.push_release(published)


def test_ask_sends_a_signed_command(acts, published, remote, settings):
    acts.reserve_endpoint(published)
    assert acts.ask_instance(published, "trial", {"discount": 6}) == {"status": 200, "problem": None, "body": {"status": "done", "lines": []}}
    payload = verify(SignedRelease(**remote.received[0]), settings.signing_public_keys)
    sent = datetime.fromisoformat(payload.pop("issued_at"))
    assert payload == {"command": "trial", "instance_id": published, "args": {"discount": 6}}
    assert abs(datetime.now(sent.tzinfo) - sent) < timedelta(minutes=1)


@pytest.mark.parametrize("answer, status, said", [
    (httpx.Response(409, json={"detail": "Chưa nhập Chiết khấu"}), 409, "Chưa nhập Chiết khấu"),
    (httpx.Response(503, json={"detail": "Bộ máy chạy luồng chưa lên"}), 503, "Bộ máy chạy luồng chưa lên"),
    (httpx.Response(502, text="<html>"), 502, "Bản chạy trả lời mã 502"),
    (httpx.ReadTimeout("x"), 503, "Không gọi được bản chạy")])
def test_ask_says_why_not(acts, published, remote, answer, status, said):
    def reply(request):
        if isinstance(answer, Exception):
            raise answer
        return answer

    acts.reserve_endpoint(published)
    remote.command = reply
    got = acts.ask_instance(published, "trial", {})
    assert got["status"] == status and said in got["problem"]
