import asyncio
from typing import Protocol

from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError

from control.provisioning.lifecycle import PauseInstance
from control.provisioning.workflow import TASK_QUEUE, ProvisionInstance

WORKFLOWS: dict[str, type] = {
    "provision": ProvisionInstance,
    "resume": ProvisionInstance,
    "pause": PauseInstance,
}


class AlreadyRunning(Exception):
    """Bản chạy này đang có một workflow chạy."""


class ProvisionStarter(Protocol):
    def start(self, instance_id: str, operation: str) -> None:
        """Bắt đầu workflow của thao tác; raise AlreadyRunning nếu bản chạy đang có workflow."""
        ...


class TemporalStarter:
    """Gọi đồng bộ từ luồng khác (endpoint sync, bộ quét qua to_thread); chạy lời gọi trên event loop của client."""

    START_TIMEOUT_SECONDS = 10

    def __init__(self, client: Client, loop: asyncio.AbstractEventLoop | None = None):
        self.client = client
        self.loop = loop or asyncio.get_running_loop()

    async def _start(self, instance_id: str, operation: str) -> None:
        try:
            await self.client.start_workflow(
                WORKFLOWS[operation].run, args=[instance_id, operation], id=f"op-{instance_id}", task_queue=TASK_QUEUE,
                id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
            )
        except WorkflowAlreadyStartedError as e:
            raise AlreadyRunning(instance_id) from e

    def start(self, instance_id: str, operation: str) -> None:
        future = asyncio.run_coroutine_threadsafe(self._start(instance_id, operation), self.loop)
        future.result(timeout=self.START_TIMEOUT_SECONDS)
