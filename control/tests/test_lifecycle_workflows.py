import uuid
from datetime import datetime
from unittest.mock import ANY

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from control.provisioning.lifecycle import (
    ListBackups,
    PauseInstance,
    PurgeInstance,
    RemoveInstance,
    RestoreInstance,
    UpgradeFleet,
    UpgradeInstance,
)
from control.provisioning.workflow import TASK_QUEUE

from .workflow_fakes import Fakes


@pytest.fixture
async def env():
    async with await WorkflowEnvironment.start_time_skipping() as e:
        yield e


def broken(message="hỏng"):
    return ApplicationError(message, non_retryable=True)


async def run(env, workflow, operation, **kw):
    fakes = Fakes(**kw)
    async with Worker(env.client, task_queue=TASK_QUEUE, workflows=[workflow], activities=fakes.all()):
        result = await env.client.execute_workflow(workflow.run, args=["inst-1", operation],
                                                   id=f"op-{uuid.uuid4()}", task_queue=TASK_QUEUE)
    return fakes, result


async def test_pause_backs_up_before_stopping(env):
    fakes, result = await run(env, PauseInstance, "pause")
    assert fakes.calls == ["backup:tam-dung", "stop", "finish:paused"] and result == "paused"


async def test_pause_backup_failure_keeps_running(env):
    fakes, _ = await run(env, PauseInstance, "pause", fail={"backup": broken("đầy ổ đĩa")})
    assert "stop" not in fakes.calls and fakes.finished == ("running", ANY)
    assert fakes.finished[1] == "Chưa tạm dừng vì không sao lưu được. đầy ổ đĩa"


async def test_pause_half_stopped_is_an_error(env):
    """Dừng hỏng giữa chừng: chỉ ghi "đang chạy" khi nó còn trả lời thật."""
    fakes, _ = await run(env, PauseInstance, "pause", fail={"stop": broken()})
    assert fakes.finished == ("running", "Chưa tạm dừng được. hỏng")
    fakes, _ = await run(env, PauseInstance, "pause", fail={"stop": broken(), "healthy": broken("502")})
    assert fakes.finished == ("error", "Chưa tạm dừng được. hỏng")


async def test_stale_pause_does_nothing(env):
    fakes, result = await run(env, PauseInstance, "pause", current=False)
    assert fakes.calls == [] and result == "stale"


# ---- nâng cấp ----

def fails_for(version, message="hỏng"):
    return lambda v: broken(message) if v == version else None


async def upgrade(env, **kw):
    return await run(env, UpgradeInstance, "upgrade", status="upgrading", args={"target": "new"}, **kw)


async def test_upgrade_happy_path(env):
    fakes, result = await upgrade(env)
    assert fakes.calls == ["backup:nang-cap", "create:new", "version:new", "finish:running"]
    assert fakes.finished == ("running", None) and fakes.changes == {"bundle_version": "new"} and result == "upgraded"


async def test_upgrade_backup_failure_touches_nothing(env):
    fakes, result = await upgrade(env, fail={"backup": broken("đầy ổ đĩa")})
    assert fakes.calls == ["backup:nang-cap", "finish:running"] and result == "skipped"
    assert fakes.finished[1] == "Chưa nâng cấp vì không sao lưu được. đầy ổ đĩa" and fakes.changes == {}


@pytest.mark.parametrize("step", ["create", "version"])
async def test_rollback_order(env, step):
    fakes, result = await upgrade(env, fail={step: fails_for("new", "api thoát mã 1")})
    tried = ["create:new"] if step == "create" else ["create:new", "version:new"]
    assert fakes.calls == ["backup:nang-cap", *tried, "create:old", "version:old", "finish:running"]
    assert fakes.finished == ("running", "Nâng lên new không được, đã lùi về old. api thoát mã 1")
    assert fakes.changes == {} and result == "rolled_back"


async def test_broken_version_is_not_tried_again(env):
    """Lệnh của driver báo hỏng thì lùi ngay, không dựng đi dựng lại bản hỏng trong lúc khách chờ."""
    fakes, _ = await upgrade(env, fail={"create": lambda v: ApplicationError("hỏng", type="DriverError")
                                        if v == "new" else None})
    assert fakes.calls.count("create:new") == 1


async def test_rollback_failure_names_backup(env):
    fakes, result = await upgrade(env, fail={"create": broken("x" * 900)})
    status, reason = fakes.finished
    assert status == result == "error" and "20261227T100000Z-nang-cap.sql.gz" in reason and len(reason) == 500


# ---- nâng cấp cả nhóm ----

async def fleet(env, slugs, **kw):
    fakes = Fakes(status="upgrading", args={"target": "new"}, **kw)
    async with Worker(env.client, task_queue=TASK_QUEUE, workflows=[UpgradeFleet, UpgradeInstance],
                      activities=fakes.all()):
        result = await env.client.execute_workflow(UpgradeFleet.run, args=[slugs, "new"],
                                                   id=f"fleet-{uuid.uuid4()}", task_queue=TASK_QUEUE)
    return fakes, result


async def test_fleet_stops_after_first_failure(env):
    slugs = [f"{x}-{uuid.uuid4().hex[:6]}" for x in "abcd"]
    fakes, result = await fleet(env, slugs, fail={"backup": lambda i, label: broken() if i == f"id-{slugs[1]}" else None})
    assert result == {"upgraded": slugs[:1], "passed_over": [], "stopped_at": slugs[1], "result": "skipped",
                      "untouched": slugs[2:]}
    assert fakes.notes == [("fleet.stopped", {**result, "target": "new"})]
    assert fakes.begun == slugs[:2]


async def test_fleet_passes_over_an_instance_that_is_no_longer_ready(env):
    """Khách vừa tạm dừng một bản trong lúc cả nhóm đang nâng: đi tiếp, không coi là hỏng."""
    slugs = [f"{x}-{uuid.uuid4().hex[:6]}" for x in "abc"]
    fakes, result = await fleet(env, slugs, not_ready={slugs[1]})
    assert result["upgraded"] == [slugs[0], slugs[2]] and result["passed_over"] == [slugs[1]]
    assert result["stopped_at"] is None and fakes.notes[0][0] == "fleet.finished"


# ---- gỡ và xóa hẳn ----

async def remove(env, status, **kw):
    return await run(env, RemoveInstance, "remove", status=status, **kw)


async def test_remove_running_backs_up_first(env):
    fakes, result = await remove(env, "running")
    assert fakes.calls == ["backup:go", "destroy:keep", "finish:removed"] and result == "removed"
    assert datetime.fromisoformat(fakes.changes["removed_at"]).tzinfo is not None


async def test_remove_running_stops_when_backup_fails(env):
    fakes, _ = await remove(env, "running", fail={"backup": broken("đầy ổ đĩa")})
    assert fakes.calls == ["backup:go", "finish:running"]
    assert fakes.finished[1] == "Chưa gỡ vì không sao lưu được. đầy ổ đĩa"


async def test_remove_paused_does_not_back_up_again(env):
    fakes, _ = await remove(env, "paused")
    assert fakes.calls == ["destroy:keep", "finish:removed"]


async def test_remove_error_goes_on_when_backup_fails(env):
    fakes, _ = await remove(env, "error", fail={"backup": broken("không có container")})
    assert fakes.calls == ["backup:go", "destroy:keep", "finish:removed"]
    assert fakes.notes == [("instance.backup_failed", {"operation": "remove", "reason": "không có container"})]


@pytest.mark.parametrize("status", ["running", "paused", "error"])
async def test_remove_failure_keeps_status(env, status):
    fakes, _ = await remove(env, status, fail={"destroy": broken()})
    assert fakes.finished == (status, "Chưa gỡ được. hỏng") and fakes.changes == {}


async def test_purge(env):
    fakes, _ = await run(env, PurgeInstance, "purge", status="removed")
    assert fakes.calls == ["destroy:data", "finish:removed"] and list(fakes.changes) == ["purged_at"]


async def test_purge_failure_is_not_marked_purged(env):
    fakes, _ = await run(env, PurgeInstance, "purge", status="removed", fail={"destroy": broken()})
    assert fakes.finished == ("removed", "Chưa xóa hẳn được. hỏng") and fakes.changes == {}


# ---- khôi phục ----

async def restore(env, status="running", **kw):
    return await run(env, RestoreInstance, "restore", status=status, args={"backup": "x.sql.gz"}, **kw)


async def test_restore_takes_safety_backup_first(env):
    fakes, result = await restore(env)
    assert fakes.calls == ["backup:khoi-phuc:keep=x.sql.gz", "restore:x.sql.gz", "create", "healthy", "push",
                           "finish:running"]
    assert fakes.finished == ("running", None) and result == "running"


async def test_restore_running_stops_when_backup_fails(env):
    fakes, _ = await restore(env, fail={"backup": broken("đầy ổ đĩa")})
    assert fakes.finished == ("running", "Chưa khôi phục vì không sao lưu được. đầy ổ đĩa") and len(fakes.calls) == 2


async def test_restore_error_goes_on_when_backup_fails(env):
    fakes, _ = await restore(env, status="error", fail={"backup": broken()})
    assert "restore:x.sql.gz" in fakes.calls and fakes.finished == ("running", None)


@pytest.mark.parametrize("status", ["running", "error"])
async def test_refused_restore_keeps_status_with_reason(env, status):
    refused = ApplicationError("Không khôi phục: file bị cắt cụt", type="RestoreRefused")
    fakes, _ = await restore(env, status=status, fail={"restore": refused})
    assert fakes.finished == (status, "Không khôi phục: file bị cắt cụt")
    assert fakes.calls.count("restore:x.sql.gz") == 1 and "create" not in fakes.calls


@pytest.mark.parametrize("step", ["restore", "create", "healthy", "push"])
async def test_restore_failure_after_the_swap_is_an_error(env, step):
    fakes, _ = await restore(env, fail={step: broken("hỏng nặng")})
    assert fakes.finished == ("error", "Khôi phục chưa xong. Bản sao lưu ngay trước đó: "
                                       "20261227T100000Z-khoi-phuc.sql.gz. hỏng nặng")


async def list_backups(env, **kw):
    fakes = Fakes(**kw)
    async with Worker(env.client, task_queue=TASK_QUEUE, workflows=[ListBackups], activities=fakes.all()):
        return await env.client.execute_workflow(ListBackups.run, "inst-1", id=f"b-{uuid.uuid4()}", task_queue=TASK_QUEUE)


async def test_list_backups(env):
    assert await list_backups(env) == {"backups": [{"name": "20261227T100000Z.sql.gz", "size": 5}], "problem": None}
    assert await list_backups(env, fail={"list": broken("không có container")}) == {
        "backups": [], "problem": "không có container"}
