from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from control.provisioning.activities import ProvisionActivities

TASK_QUEUE = "provisioning"
REASON_CHARS = 500

SHORT = dict(start_to_close_timeout=timedelta(seconds=30), retry_policy=RetryPolicy(maximum_attempts=5))
# Bước chỉ đụng CSDL trung tâm, làm lại được: chờ tới khi CSDL trở lại. Bỏ cuộc thì bộ quét sẽ làm lại cả thao tác.
UNTIL_DONE = dict(start_to_close_timeout=timedelta(seconds=30),
                  retry_policy=RetryPolicy(maximum_interval=timedelta(seconds=30)))

# Các bước chạy lệnh docker, ở hàng đợi riêng; xem worker.serve.
DOCKER_STEPS = {"create_instance", "backup_instance", "stop_instance", "destroy_instance", "restore_instance"}


def docker_queue(queue: str) -> str:
    return f"{queue}-docker"


async def docker_step(method, args: list, **options):
    return await workflow.execute_activity_method(method, args=args, task_queue=docker_queue(workflow.info().task_queue),
                                                  heartbeat_timeout=timedelta(seconds=30), **options)


def root_message(err: BaseException) -> str:
    """Lỗi gốc, đã cắt cho vừa cột lý do."""
    while getattr(err, "cause", None) is not None:
        err = err.cause
    return (getattr(err, "message", None) or str(err))[:REASON_CHARS]


async def load(instance_id: str, operation: str) -> dict | None:
    return await workflow.execute_activity_method(ProvisionActivities.load_operation, args=[instance_id, operation],
                                                  **UNTIL_DONE)


async def finish(instance_id: str, operation: str, status: str, reason: str | None = None, **changes) -> str:
    await workflow.execute_activity_method(
        ProvisionActivities.finish_operation,
        args=[instance_id, operation, status, reason and reason[:REASON_CHARS], changes], **UNTIL_DONE)
    return status


async def create(instance_id: str, bundle_version: str | None = None, *, give_up_early: bool = False) -> None:
    """give_up_early: driver báo hỏng thì thôi ngay, chỉ thử lại khi mất worker."""
    await docker_step(
        ProvisionActivities.create_instance, [instance_id, bundle_version],
        start_to_close_timeout=timedelta(minutes=15),
        retry_policy=RetryPolicy(maximum_attempts=3,
                                 non_retryable_error_types=["DriverError", "Untouched"] if give_up_early else None),
    )


async def wait_and_push(instance_id: str) -> None:
    await workflow.execute_activity_method(
        ProvisionActivities.wait_healthy, instance_id,
        start_to_close_timeout=timedelta(seconds=30), schedule_to_close_timeout=timedelta(minutes=5),
        retry_policy=RetryPolicy(initial_interval=timedelta(seconds=2), maximum_interval=timedelta(seconds=10)),
    )
    await workflow.execute_activity_method(ProvisionActivities.push_release, instance_id, **SHORT)


@workflow.defn
class ProvisionInstance:
    """Tạo lần đầu, thử lại, chạy lại sau tạm dừng, dựng lại sau khi gỡ: đều là đưa bản chạy lên rồi gửi bản phát hành."""

    @workflow.run
    async def run(self, instance_id: str, operation: str) -> str:
        if await load(instance_id, operation) is None:
            return "stale"
        try:
            await workflow.execute_activity_method(ProvisionActivities.reserve_endpoint, instance_id, **SHORT)
            await create(instance_id)
            await wait_and_push(instance_id)
        except ActivityError as e:
            return await finish(instance_id, operation, "error", root_message(e))
        return await finish(instance_id, operation, "running")
