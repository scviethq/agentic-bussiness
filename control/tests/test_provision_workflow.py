import asyncio
import threading
import time
import uuid
from datetime import UTC, datetime

import pytest
from temporalio import activity
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment

from control.provisioning.workflow import TASK_QUEUE, ProvisionInstance
from control.worker import serve

from .workflow_fakes import Fakes


@pytest.fixture
async def env():
    async with await WorkflowEnvironment.start_time_skipping() as e:
        yield e


async def run_with_fakes(env, *, create_raises=None, workflow_id=None, **kw):
    fakes = Fakes(fail={"create": lambda version: create_raises}, **kw)
    async with serve(env.client, [ProvisionInstance], fakes.all()):
        result = await env.client.execute_workflow(
            ProvisionInstance.run, args=["inst-1", "provision"], id=workflow_id or f"op-{uuid.uuid4()}",
            task_queue=TASK_QUEUE, id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE)
    return fakes, result


async def test_happy_path_order(env):
    fakes, result = await run_with_fakes(env)
    assert fakes.calls == ["reserve", "create", "healthy", "push", "finish:running"]
    assert fakes.finished == ("running", None) and result == "running"


async def test_driver_failure_marks_error_with_reason(env):  # Điểm soát 4
    fakes, result = await run_with_fakes(env, create_raises=ApplicationError("Cannot connect to the Docker daemon"))
    assert fakes.finished[0] == "error" and "Docker" in fakes.finished[1]
    assert fakes.calls.count("create") == 3 and "healthy" not in fakes.calls and result == "error"


async def test_error_reason_cut_to_500_chars(env):
    fakes, _ = await run_with_fakes(env, create_raises=ApplicationError("x" * 2000, non_retryable=True))
    assert fakes.finished[0] == "error" and len(fakes.finished[1]) == 500


async def test_operation_already_done_is_not_repeated(env):
    """Bộ quét đọc trước, workflow cũ xong ngay sau đó: lần gọi lại không được làm gì."""
    fakes, result = await run_with_fakes(env, current=False)
    assert fakes.calls == [] and result == "stale"


async def test_retry_after_error_completes(env):
    wid = f"op-{uuid.uuid4()}"
    _, first = await run_with_fakes(env, create_raises=ApplicationError("boom", non_retryable=True), workflow_id=wid)
    _, second = await run_with_fakes(env, workflow_id=wid)
    assert (first, second) == ("error", "running")


@pytest.mark.slow
async def test_lost_worker_detected_by_heartbeat():
    """Server dev thật, không tua thời gian: lần thử 1 ngừng gửi nhịp -> lần thử 2 bắt đầu trong vòng 60 giây."""
    client = await Client.connect("localhost:7233")
    starts: list[tuple[int, float]] = []
    release = threading.Event()
    acts = Fakes().all()

    @activity.defn(name="create_instance")
    def create_instance(instance_id: str, bundle_version: str | None = None) -> None:
        info = activity.info()
        starts.append((info.attempt, time.monotonic()))
        activity.heartbeat()  # gọi được từ luồng của activity đồng bộ
        if info.attempt == 1:
            release.wait(90)  # như worker treo: không gửi nhịp nữa

    acts = [a for a in acts if a.__name__ != "create_instance"] + [create_instance]
    queue = f"{TASK_QUEUE}-test-{uuid.uuid4().hex[:6]}"
    async with serve(client, [ProvisionInstance], acts, queue=queue):
        try:
            result = await asyncio.wait_for(client.execute_workflow(
                ProvisionInstance.run, args=["inst-1", "provision"], id=f"op-test-{uuid.uuid4()}", task_queue=queue), 120)
        finally:
            release.set()
    assert [a for a, _ in starts] == [1, 2] and starts[1][1] - starts[0][1] < 60 and result == "running"


async def test_waiting_for_a_free_slot_does_not_use_up_the_time_limit():
    """Bốn bản đang sao lưu lâu không được làm lệnh của bản thứ năm quá giờ khi còn chưa bắt đầu."""
    client = await Client.connect("localhost:7233")
    waits: list[float] = []

    @activity.defn(name="create_instance")
    def create_instance(instance_id: str, bundle_version: str | None = None) -> None:
        waits.append((datetime.now(UTC) - activity.info().started_time).total_seconds())
        time.sleep(1)

    acts = [a for a in Fakes().all() if a.__name__ != "create_instance"] + [create_instance]
    queue = f"{TASK_QUEUE}-test-{uuid.uuid4().hex[:6]}"
    async with serve(client, [ProvisionInstance], acts, queue=queue, docker_slots=1):
        await asyncio.gather(*(client.execute_workflow(
            ProvisionInstance.run, args=[f"inst-{i}", "provision"], id=f"op-test-{uuid.uuid4()}", task_queue=queue)
            for i in range(3)))
    assert len(waits) == 3 and max(waits) < 0.7, waits
