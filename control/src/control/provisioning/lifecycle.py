"""Workflow của các thao tác trên bản chạy đã có: tạm dừng, nâng cấp, khôi phục, gỡ, xóa hẳn.

Quy tắc chung: sao lưu trước khi đụng tới bản đang chạy; sao lưu hỏng thì dừng lại, bản chạy giữ nguyên.
"""
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from control.provisioning.activities import ProvisionActivities
    from control.provisioning.workflow import finish, load, root_message

LONG = dict(start_to_close_timeout=timedelta(minutes=30), heartbeat_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(maximum_attempts=3))


async def backup(instance_id: str, label: str) -> str:
    return await workflow.execute_activity_method(ProvisionActivities.backup_instance, args=[instance_id, label], **LONG)


async def status_after_failure(instance_id: str) -> str:
    """Lệnh dừng hoặc gỡ hỏng giữa chừng: chỉ coi là đang chạy khi nó còn trả lời thật."""
    try:
        await workflow.execute_activity_method(
            ProvisionActivities.wait_healthy, instance_id, schedule_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(initial_interval=timedelta(seconds=2)))
    except ActivityError:
        return "error"
    return "running"


@workflow.defn
class PauseInstance:
    @workflow.run
    async def run(self, instance_id: str, operation: str) -> str:
        if await load(instance_id, operation) is None:
            return "stale"
        try:
            await backup(instance_id, "tam-dung")
        except ActivityError as e:
            return await finish(instance_id, operation, "running",
                                f"Chưa tạm dừng vì không sao lưu được. {root_message(e)}")
        try:
            await workflow.execute_activity_method(ProvisionActivities.stop_instance, instance_id, **LONG)
        except ActivityError as e:
            return await finish(instance_id, operation, await status_after_failure(instance_id),
                                f"Chưa tạm dừng được. {root_message(e)}")
        return await finish(instance_id, operation, "paused")
