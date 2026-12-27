import uuid
from unittest.mock import ANY

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from control.provisioning.lifecycle import PauseInstance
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
