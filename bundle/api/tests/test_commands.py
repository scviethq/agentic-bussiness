"""Lệnh đã ký từ trung tâm. Phần chạy thử thật nằm ở services/engine/tests/test_trial.py và tests/e2e."""
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa
from engine.desk import NotAllowed
from engine.explain import TraceLine
from engine.trial import TrialResult
from release_signing import generate_keypair, sign

NOW = datetime(2026, 12, 29, 9, 30, tzinfo=UTC)


@pytest.fixture
def command(keypair, settings):
    def make(private=keypair[0], age=timedelta(0), **changed):
        payload = {"command": "trial", "instance_id": settings.instance_id, "issued_at": (datetime.now(UTC) - age).isoformat(),
                   "args": {"workflow_id": "wf_quick_order", "values": {"discount": 6}}} | changed
        return sign(payload, private).model_dump()

    return make


@pytest.fixture
def ran(client, monkeypatch, engine):
    """Bộ máy đang sống, còn phần chạy thật thì thay bằng một câu trả lời viết sẵn."""
    calls = []

    async def connect(settings):
        return "temporal"

    async def run(engine, desk, sources, workflow_id, values, request_id, customer_id):
        calls.append((workflow_id, values, request_id))
        if values.get("discount") == 101:
            raise NotAllowed("Chiết khấu phải là số từ 0 đến 100")
        return TrialResult("done", [TraceLine(NOW, "Xét chiết khấu", "cần Trưởng phòng duyệt", {"row": 2})])

    monkeypatch.setattr("instance_api.commands.connect", connect)
    monkeypatch.setattr("engine.trial.run", run)
    beat(engine, client.app.state.settings.bundle_version)
    return calls


def beat(engine, version):
    with engine.begin() as c:
        c.execute(sa.text("DELETE FROM runtime.worker_beat"))
        if version:
            c.execute(sa.text("INSERT INTO runtime.worker_beat (bundle_version, at) VALUES (:v, now())"), {"v": version})


def post(client, body):
    return client.post("/internal/command", json=body)


def test_trial(client, command, ran):
    r = post(client, command())
    assert (r.status_code, r.json()) == (200, {"status": "done", "lines": [
        {"at": "2026-12-29T09:30:00Z", "step": "Xét chiết khấu", "text": "cần Trưởng phòng duyệt"}]})
    assert ran[0][:2] == ("wf_quick_order", {"discount": 6})


def test_same_command_again_is_the_same_run(client, command, ran):
    """Ai chép được gói tin và gửi lại thì cũng chỉ nhận lại hồ sơ cũ."""
    body = command()
    post(client, body), post(client, body), post(client, command(args={"workflow_id": "wf_quick_order", "values": {"discount": 7}}))
    first, again, other = (request_id for *_, request_id in ran)
    assert first == again != other


def test_command_old_or_for_another_instance_or_unsigned(client, command, ran):
    for body, status, why in [
        (command(private=generate_keypair()[0]), 401, "Chữ ký"),
        (command() | {"signature": "sai"}, 401, "Chữ ký"),
        (command(instance_id="cai-khac"), 403, "bản chạy khác"),
        (command(age=timedelta(minutes=6)), 403, "quá 5 phút"),
        (command(age=timedelta(minutes=-6)), 403, "quá 5 phút"),
        (command(issued_at="hôm qua"), 422, "Nội dung lệnh"),
        (command(issued_at="2026-12-29T09:30:00"), 422, "Nội dung lệnh"),
        (command(command="drop"), 422, "Nội dung lệnh"),
        (command(args={}), 422, "Nội dung lệnh"),
    ]:
        r = post(client, body)
        assert r.status_code == status and why in r.json()["detail"], r.text
    assert ran == []


def test_release_is_not_a_command_and_back(client, command, signer, ran, engine, rows):
    assert post(client, signer()).status_code == 422
    assert client.post("/internal/release", json=command()).status_code == 422
    assert ran == [] and rows(engine, "design.release") == 0


def test_refusal_reaches_the_studio(client, command, ran):
    r = post(client, command(args={"workflow_id": "wf_quick_order", "values": {"discount": 101}}))
    assert (r.status_code, r.json()) == (409, {"detail": "Chiết khấu phải là số từ 0 đến 100"})


def test_engine_not_up(client, command, ran, engine):
    beat(engine, None)
    r = post(client, command())
    assert r.status_code == 503 and "Bộ máy chạy luồng chưa lên" in r.json()["detail"] and ran == []


# ---- con số doanh nghiệp tự đặt


@pytest.fixture
def released(client, signer):
    from blueprint import load_example

    doc = load_example("minh-phat")
    assert client.post("/internal/release", json=signer(blueprint=doc)).status_code == 200
    return doc


def say(client, command, name, **args):
    return post(client, command(command=name, args=args))


SEVEN = [{"param": "self_approve_max", "value": 7}]


def test_numbers_need_no_engine(client, command, released):
    r = say(client, command, "config.state")
    assert r.status_code == 200 and r.json()["base"] == 0
    assert next(p for p in r.json()["params"] if p["param"] == "self_approve_max")["value"] == 5


def test_numbers_before_the_first_release(client, command):
    r = say(client, command, "config.state")
    assert r.status_code == 409 and "chưa nhận bản phát hành" in r.json()["detail"]


def propose(client, command, changes, by="lan@example.vn", base=0):
    return say(client, command, "config.propose", changes=changes, by=by, others=True, reason="Khuyến mãi", base=base)


def test_propose_then_confirm(client, command, released):
    r = propose(client, command, SEVEN)
    assert (r.status_code, r.json()["versions"][0]["status"]) == (200, "waiting")
    r = say(client, command, "config.decide", no=1, by="binh@example.vn", approve=True)
    [v] = r.json()["versions"]
    assert (v["status"], v["decided_by"], v["changes"]) == ("applied", "binh@example.vn", [{"param": "self_approve_max", "org_unit_id": None, "value": 7}])


def test_replayed_command_makes_one_version(client, command, released, rows, engine):
    body = command(command="config.propose", args={"changes": [{"param": "big_order", "value": 300_000_000}], "by": "lan@example.vn", "others": True,
                                                   "reason": "x", "base": 0})
    assert post(client, body).status_code == post(client, body).status_code == 200
    assert rows(engine, "config.version") == 1


def test_refused_change(client, command, released):
    r = propose(client, command, [{"param": "self_approve_max", "value": 11}])
    assert r.status_code == 409 and "từ 0 đến 10" in r.json()["detail"]


def test_holidays(client, command, released):
    r = say(client, command, "config.holidays", days={"2027-02-05": "Tết"}, by="lan@example.vn", reason="Tết", base=0)
    assert (r.status_code, r.json()["holidays"]) == (200, [["2027-02-05", "Tết"]])


def narrower(doc):
    return doc | {"params": doc["params"] | {"big_order": doc["params"]["big_order"] | {"max": 250_000_000}}}


def test_publish_blocked_by_a_number_out_of_range(client, command, signer, released, rows, engine):
    propose(client, command, [{"param": "big_order", "value": 300_000_000}])
    r = client.post("/internal/release", json=signer(seq=2, version=2, blueprint=narrower(released)))
    assert r.status_code == 422 and rows(engine, "design.release") == 1
    said = r.json()["detail"]["message"]
    assert "Đơn giá trị lớn" in said and "300.000.000 đồng" in said and "250.000.000" in said


def test_going_back_is_never_blocked(client, command, signer, released):
    propose(client, command, [{"param": "big_order", "value": 300_000_000}])
    assert client.post("/internal/release", json=signer(seq=2, version=1, blueprint=narrower(released), accepted_before=True)).status_code == 200
    big = next(p for p in say(client, command, "config.state").json()["params"] if p["param"] == "big_order")
    assert (big["value"], big["fallen_back"]) == (200_000_000, True)


def test_schedule(client, command, released, engine):
    r = say(client, command, "schedule.state")
    assert r.status_code == 200, r.text
    duty = next(d for d in r.json()["duties"] if d["duty_id"] == "duty_debt_file")
    assert (duty["name"], duty["role"], duty["waiting_for"]) == ("Nhắc nạp file công nợ", "Kế toán trưởng", None) and duty["next_at"].endswith("+07:00")
    assert r.json()["past"] == []
