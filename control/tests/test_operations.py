import threading
from datetime import datetime

import pytest
import sqlalchemy as sa
from fastapi import HTTPException

from control.models import Instance
from control.operations import begin_operation
from control.provisioning import reconcile
from control.provisioning.activities import ProvisionActivities
from control.provisioning.starter import AlreadyRunning


@pytest.fixture
def acts(session_factory, settings):
    return ProvisionActivities(session_factory, lambda server: None, settings)


def row(engine, columns="status, status_reason, operation"):
    with engine.connect() as c:
        return c.execute(sa.text(f"SELECT {columns} FROM registry.instance")).one()


def test_two_operations_at_once_one_wins(session_factory, instance_id, set_instance):  # Điểm soát 4
    set_instance(status="running")
    barrier, results = threading.Barrier(2), []

    def press(operation):
        with session_factory() as s:
            inst = s.scalars(sa.select(Instance)).one()  # cả hai đều đã đọc thấy "đang rảnh"
            barrier.wait()
            try:
                begin_operation(s, inst, operation, allowed={"running"})
                s.commit()
                results.append(operation)
            except HTTPException as e:
                results.append((e.status_code, e.detail))

    threads = [threading.Thread(target=press, args=(op,)) for op in ("pause", "upgrade")]
    [t.start() for t in threads]
    [t.join(10) for t in threads]
    refused = [r for r in results if isinstance(r, tuple)]
    assert len(results) == 2 and refused == [(409, "Đang có thao tác khác trên bản chạy này")]


@pytest.mark.parametrize("operation,during", [("provision", "provisioning"), ("resume", "provisioning"),
                                              ("upgrade", "upgrading"), ("pause", "running"), ("restore", "running"),
                                              ("remove", "running")])
def test_status_while_operation_runs(session, engine, instance_id, set_instance, operation, during):
    set_instance(status="running", status_reason="lý do cũ")
    begin_operation(session, session.scalars(sa.select(Instance)).one(), operation, allowed={"running"}, args={"a": 1})
    session.commit()
    assert tuple(row(engine, "status, status_reason, operation, operation_args")) == (during, None, operation, {"a": 1})


def test_wrong_status_refused(session, instance_id):
    with pytest.raises(HTTPException) as e:
        begin_operation(session, session.scalars(sa.select(Instance)).one(), "pause", allowed={"running"})
    assert e.value.status_code == 409 and e.value.detail == "Không tạm dừng được khi bản chạy đang là bản nháp"


def test_finish_operation_clears_and_audits(acts, engine, session, instance_id, set_instance):
    set_instance(status="upgrading", operation="upgrade", operation_args={"target": "0.2.0"})
    acts.finish_operation(instance_id, "upgrade", "running", None, {"bundle_version": "0.2.0"})
    assert tuple(row(engine, "status, operation, operation_args, bundle_version")) == ("running", None, {}, "0.2.0")
    action, data = session.execute(sa.text("SELECT action, data FROM audit.entry ORDER BY id DESC LIMIT 1")).one()
    assert action == "instance.running" and data["operation"] == "upgrade"
    assert data["changes"] == {"bundle_version": "0.2.0"}


def test_finish_operation_parses_times(acts, engine, instance_id, set_instance):
    set_instance(status="running", operation="remove")
    acts.finish_operation(instance_id, "remove", "removed", None, {"removed_at": "2026-12-27T10:00:00+00:00"})
    assert row(engine, "removed_at").removed_at == datetime.fromisoformat("2026-12-27T10:00:00+00:00")


def test_finish_twice_does_not_end_the_next_operation(acts, engine, instance_id, set_instance):
    """Lần thử lại của activity tới sau khi người dùng đã bấm thao tác khác."""
    set_instance(status="provisioning", operation="resume")
    acts.finish_operation(instance_id, "pause", "paused", None, {})
    assert tuple(row(engine)) == ("provisioning", None, "resume")


def test_load_operation_ignores_an_operation_already_done(acts, instance_id, set_instance):
    set_instance(status="running", operation="upgrade", operation_args={"target": "0.2.0"}, bundle_version="0.1.0")
    assert acts.load_operation(instance_id, "upgrade") == {"status": "running", "bundle_version": "0.1.0",
                                                           "args": {"target": "0.2.0"}}
    set_instance(operation=None)
    assert acts.load_operation(instance_id, "upgrade") is None


def test_reconcile_restarts_any_stuck_operation(session_factory, starter, instance_id, set_instance, age_instance):
    set_instance(status="upgrading", operation="upgrade")
    assert reconcile.run_once(session_factory, starter) == 0  # chưa quá 60 giây
    age_instance(seconds=61)
    assert reconcile.run_once(session_factory, starter) == 1
    assert starter.started == [(instance_id, "upgrade")]


def test_reconcile_ignores_idle_instances(session_factory, starter, instance_id, set_instance, age_instance):
    set_instance(status="provisioning")
    age_instance(seconds=61)
    assert reconcile.run_once(session_factory, starter) == 0 and starter.started == []


def test_start_waits_for_the_previous_workflow_to_close(client, starter, business):
    """Thao tác trước vừa ghi xong nhưng workflow của nó chưa đóng hẳn: không bắt người dùng chờ bộ quét."""
    starter.fail_with(AlreadyRunning(), times=2)
    assert client.post("/api/businesses/duc-anh/publish").status_code == 202
    assert len(starter.started) == 1
