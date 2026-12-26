import asyncio
from typing import Protocol

from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError


class AlreadyRunning(Exception):
    """Workflow cấp phát cho bản chạy này đang chạy."""


class ProvisionStarter(Protocol):
    def start_provision(self, instance_id: str) -> None:
        """Bắt đầu workflow cấp phát; raise AlreadyRunning nếu nó đang chạy."""
        ...


class TemporalStarter:
    """Gọi đồng bộ từ luồng khác (endpoint sync, bộ quét qua to_thread); chạy lời gọi trên event loop của client."""

    START_TIMEOUT_SECONDS = 10

    def __init__(self, client: Client, loop: asyncio.AbstractEventLoop | None = None):
        self.client = client
        self.loop = loop or asyncio.get_running_loop()

    async def _start(self, instance_id: str) -> None:
        from control.provisioning.workflow import TASK_QUEUE, ProvisionInstance

        try:
            await self.client.start_workflow(
                ProvisionInstance.run, instance_id, id=f"provision-{instance_id}", task_queue=TASK_QUEUE,
                id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
            )
        except WorkflowAlreadyStartedError as e:
            raise AlreadyRunning(instance_id) from e

    def start_provision(self, instance_id: str) -> None:
        future = asyncio.run_coroutine_threadsafe(self._start(instance_id), self.loop)
        future.result(timeout=self.START_TIMEOUT_SECONDS)
