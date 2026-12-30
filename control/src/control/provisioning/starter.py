import asyncio
import uuid
from datetime import timedelta
from typing import Any, Protocol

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
from control.provisioning.release import AskInstance, PublishRelease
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
ALL_WORKFLOWS = [*set(WORKFLOWS.values()), UpgradeFleet, ListBackups, AskInstance]


class AlreadyRunning(Exception):
    """Bản chạy này đang có một workflow chạy."""


class BackupsUnavailable(Exception):
    """Chưa đọc được danh sách sao lưu; nội dung là lý do."""


class InstanceRefused(Exception):
    """Bản chạy không làm lệnh này; nội dung là lý do. `asked_wrong`: người gửi phải sửa gì đó, không phải lỗi đường truyền."""

    def __init__(self, message: str, asked_wrong: bool = False):
        self.asked_wrong = asked_wrong
        super().__init__(message)


SILENT = "Bộ phận triển khai không trả lời, hãy thử lại sau ít phút."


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

    def ask(self, instance_id: str, command: str, args: dict) -> Any:
        """Gửi một lệnh cho bản chạy, chờ có hạn. raise InstanceRefused."""
        ...


class TemporalStarter:
    """Gọi đồng bộ từ luồng khác (endpoint sync, bộ quét qua to_thread); chạy lời gọi trên event loop của client."""

    START_TIMEOUT_SECONDS = 10
    LIST_TIMEOUT_SECONDS = 55  # qua Coolify mỗi lần hỏi mất vài giây; nginx của Studio cắt ở 60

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

    def _wait_for(self, workflow: type, args: list, name: str) -> dict:
        """Chạy một workflow rồi chờ câu trả lời."""
        limit = self.LIST_TIMEOUT_SECONDS
        return self._call(self.client.execute_workflow(
            workflow.run, args=args, id=f"{name}-{uuid.uuid4()}", task_queue=self.task_queue,
            execution_timeout=timedelta(seconds=limit)), timeout=limit + 5)

    def list_backups(self, instance_id: str) -> list[dict]:
        try:
            answer = self._wait_for(ListBackups, [instance_id], f"backups-{instance_id}")
        except Exception as e:
            raise BackupsUnavailable(SILENT) from e
        if answer["problem"]:
            raise BackupsUnavailable(answer["problem"])
        return answer["backups"]

    def ask(self, instance_id: str, command: str, args: dict) -> Any:
        try:
            answer = self._wait_for(AskInstance, [instance_id, command, args], f"ask-{instance_id}")
        except Exception as e:
            raise InstanceRefused(SILENT) from e
        if answer["problem"]:
            raise InstanceRefused(answer["problem"], asked_wrong=answer["status"] in (409, 422))
        return answer["body"]
