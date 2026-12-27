import asyncio
from typing import Protocol

from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError

from control.provisioning.lifecycle import PauseInstance, PurgeInstance, RemoveInstance, UpgradeFleet, UpgradeInstance
from control.provisioning.workflow import TASK_QUEUE, ProvisionInstance

WORKFLOWS: dict[str, type] = {
    "provision": ProvisionInstance,
    "resume": ProvisionInstance,
    "pause": PauseInstance,
    "upgrade": UpgradeInstance,
    "remove": RemoveInstance,
    "purge": PurgeInstance,
}
ALL_WORKFLOWS = [*set(WORKFLOWS.values()), UpgradeFleet]


class AlreadyRunning(Exception):
    """Bản chạy này đang có một workflow chạy."""


class ProvisionStarter(Protocol):
    def start(self, instance_id: str, operation: str) -> None:
        """Bắt đầu workflow của thao tác; raise AlreadyRunning nếu bản chạy đang có workflow."""
        ...

    def start_fleet(self, slugs: list[str], target: str) -> None:
        """Nâng cấp lần lượt nhiều business; raise AlreadyRunning nếu đang có một đợt."""
        ...


class TemporalStarter:
    """Gọi đồng bộ từ luồng khác (endpoint sync, bộ quét qua to_thread); chạy lời gọi trên event loop của client."""

    START_TIMEOUT_SECONDS = 10

    def __init__(self, client: Client, loop: asyncio.AbstractEventLoop | None = None,
                 fleet_id: str = "fleet-upgrade"):
        self.client = client
        self.fleet_id = fleet_id
        self.loop = loop or asyncio.get_running_loop()

    async def _start(self, workflow: type, args: list, workflow_id: str) -> None:
        try:
            await self.client.start_workflow(workflow.run, args=args, id=workflow_id, task_queue=TASK_QUEUE,
                                             id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE)
        except WorkflowAlreadyStartedError as e:
            raise AlreadyRunning(workflow_id) from e

    def _call(self, coroutine):
        return asyncio.run_coroutine_threadsafe(coroutine, self.loop).result(timeout=self.START_TIMEOUT_SECONDS)

    def start(self, instance_id: str, operation: str) -> None:
        self._call(self._start(WORKFLOWS[operation], [instance_id, operation], f"op-{instance_id}"))

    def start_fleet(self, slugs: list[str], target: str) -> None:
        self._call(self._start(UpgradeFleet, [slugs, target], self.fleet_id))
