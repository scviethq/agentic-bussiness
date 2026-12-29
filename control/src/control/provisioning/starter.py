import asyncio
import uuid
from datetime import timedelta
from typing import Protocol

from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError

from control.provisioning.lifecycle import (
    ListBackups,
    PauseInstance,
    PurgeInstance,
    RemoveInstance,
    RestoreInstance,
    UpgradeFleet,
    UpgradeInstance,
)
from control.provisioning.release import PublishRelease
from control.provisioning.workflow import TASK_QUEUE, ProvisionInstance

WORKFLOWS: dict[str, type] = {
    "provision": ProvisionInstance,
    "resume": ProvisionInstance,
    "pause": PauseInstance,
    "upgrade": UpgradeInstance,
    "restore": RestoreInstance,
    "remove": RemoveInstance,
    "purge": PurgeInstance,
    "release": PublishRelease,
}
ALL_WORKFLOWS = [*set(WORKFLOWS.values()), UpgradeFleet, ListBackups]


class AlreadyRunning(Exception):
    """Bản chạy này đang có một workflow chạy."""


class BackupsUnavailable(Exception):
    """Chưa đọc được danh sách sao lưu; nội dung là lý do."""


class ProvisionStarter(Protocol):
    def start(self, instance_id: str, operation: str) -> None:
        """Bắt đầu workflow của thao tác; raise AlreadyRunning nếu bản chạy đang có workflow."""
        ...

    def start_fleet(self, slugs: list[str], target: str) -> None:
        """Nâng cấp lần lượt nhiều business; raise AlreadyRunning nếu đang có một đợt."""
        ...

    def list_backups(self, instance_id: str) -> list[dict]:
        """Hỏi worker, chờ có hạn. raise BackupsUnavailable."""
        ...


class TemporalStarter:
    """Gọi đồng bộ từ luồng khác (endpoint sync, bộ quét qua to_thread); chạy lời gọi trên event loop của client."""

    START_TIMEOUT_SECONDS = 10
    LIST_TIMEOUT_SECONDS = 55  # qua Coolify mỗi lần hỏi mất vài giây

    def __init__(self, client: Client, loop: asyncio.AbstractEventLoop | None = None,
                 fleet_id: str = "fleet-upgrade", task_queue: str = TASK_QUEUE):
        self.client = client
        self.fleet_id = fleet_id
        self.task_queue = task_queue
        self.loop = loop or asyncio.get_running_loop()

    async def _start(self, workflow: type, args: list, workflow_id: str) -> None:
        try:
            await self.client.start_workflow(workflow.run, args=args, id=workflow_id, task_queue=self.task_queue,
                                             id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE)
        except WorkflowAlreadyStartedError as e:
            raise AlreadyRunning(workflow_id) from e

    def _call(self, coroutine, timeout: float | None = None):
        return asyncio.run_coroutine_threadsafe(coroutine, self.loop).result(timeout or self.START_TIMEOUT_SECONDS)

    def start(self, instance_id: str, operation: str) -> None:
        self._call(self._start(WORKFLOWS[operation], [instance_id, operation], f"op-{instance_id}"))

    def start_fleet(self, slugs: list[str], target: str) -> None:
        self._call(self._start(UpgradeFleet, [slugs, target], self.fleet_id))

    def list_backups(self, instance_id: str) -> list[dict]:
        limit = self.LIST_TIMEOUT_SECONDS
        try:
            answer = self._call(self.client.execute_workflow(
                ListBackups.run, instance_id, id=f"backups-{instance_id}-{uuid.uuid4()}", task_queue=self.task_queue,
                execution_timeout=timedelta(seconds=limit)), timeout=limit + 5)
        except Exception as e:
            raise BackupsUnavailable("Bộ phận triển khai không trả lời, hãy thử lại sau ít phút.") from e
        if answer["problem"]:
            raise BackupsUnavailable(answer["problem"])
        return answer["backups"]
