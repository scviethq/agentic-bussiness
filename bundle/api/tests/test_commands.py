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

    async def run(engine, desk, sources, workflow_id, values, request_id):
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
