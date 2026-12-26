import asyncio
import threading
import time
import uuid
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor

import pytest
from temporalio import activity
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from control.provisioning.workflow import TASK_QUEUE, ProvisionInstance


@pytest.fixture
async def env():
    async with await WorkflowEnvironment.start_time_skipping() as e:
        yield e


def fake_activities(calls: list, create_raises: Exception | None = None):
    @activity.defn(name="reserve_endpoint")
    async def reserve_endpoint(instance_id: str) -> str:
        calls.append("reserve_endpoint")
        return "http://127.0.0.1:20000"

    @activity.defn(name="create_instance")
    async def create_instance(instance_id: str) -> None:
        calls.append("create_instance")
        if create_raises is not None:
            raise create_raises

    @activity.defn(name="wait_healthy")
    async def wait_healthy(instance_id: str) -> None:
        calls.append("wait_healthy")

    @activity.defn(name="push_release")
    async def push_release(instance_id: str) -> int:
        calls.append("push_release")
        return 1

    @activity.defn(name="mark_status")
    async def mark_status(instance_id: str, status: str, reason: str | None) -> None:
        calls.append(("mark_status", status, reason))

    return [reserve_endpoint, create_instance, wait_healthy, push_release, mark_status]


async def run_with_fakes(env, *, create_raises=None, workflow_id=None, calls=None):
    calls = [] if calls is None else calls
    async with Worker(env.client, task_queue=TASK_QUEUE, workflows=[ProvisionInstance],
                      activities=fake_activities(calls, create_raises)):
        result = await env.client.execute_workflow(
            ProvisionInstance.run, "inst-1", id=workflow_id or f"provision-{uuid.uuid4()}", task_queue=TASK_QUEUE,
            id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE)
    return calls, result


async def test_happy_path_order(env):
    calls, result = await run_with_fakes(env)
    assert calls == ["reserve_endpoint", "create_instance", "wait_healthy", "push_release",
                     ("mark_status", "running", None)]
    assert result == "running"


async def test_driver_failure_marks_error_with_reason(env):  # Điểm soát 4
    calls, result = await run_with_fakes(env, create_raises=ApplicationError("Cannot connect to the Docker daemon"))
    assert calls[-1][:2] == ("mark_status", "error") and "Docker" in calls[-1][2]
    assert calls.count("create_instance") == 3 and "wait_healthy" not in calls and result == "error"


async def test_error_reason_cut_to_500_chars(env):
    calls, _ = await run_with_fakes(env, create_raises=ApplicationError("x" * 2000, non_retryable=True))
    assert calls[-1][1] == "error" and len(calls[-1][2]) == 500


async def test_retry_after_error_completes(env):
    wid = f"provision-{uuid.uuid4()}"
    _, first = await run_with_fakes(env, create_raises=ApplicationError("boom", non_retryable=True), workflow_id=wid)
    _, second = await run_with_fakes(env, workflow_id=wid)
    assert (first, second) == ("error", "running")


@pytest.mark.slow
async def test_lost_worker_detected_by_heartbeat():
    """Server dev thật, không tua thời gian: lần thử 1 ngừng gửi nhịp -> lần thử 2 bắt đầu trong vòng 60 giây."""
    client = await Client.connect("localhost:7233")
    starts: list[tuple[int, float]] = []
    release = threading.Event()
    calls: list = []
    acts = fake_activities(calls)

    @activity.defn(name="create_instance")
    def create_instance(instance_id: str) -> None:
        info = activity.info()
        starts.append((info.attempt, time.monotonic()))
        activity.heartbeat()  # gọi được từ luồng của activity đồng bộ
        if info.attempt == 1:
            release.wait(90)  # như worker treo: không gửi nhịp nữa

    acts = [a for a in acts if a.__name__ != "create_instance"] + [create_instance]
    queue = f"{TASK_QUEUE}-test-{uuid.uuid4().hex[:6]}"
    with ThreadPoolExecutor(max_workers=4) as pool:
        async with Worker(client, task_queue=queue, workflows=[ProvisionInstance], activities=acts,
                          activity_executor=pool, graceful_shutdown_timeout=timedelta(seconds=1)):
            try:
                result = await asyncio.wait_for(client.execute_workflow(
                    ProvisionInstance.run, "inst-1", id=f"provision-test-{uuid.uuid4()}", task_queue=queue), 120)
            finally:
                release.set()
    assert [a for a, _ in starts] == [1, 2] and starts[1][1] - starts[0][1] < 60 and result == "running"
