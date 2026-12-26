from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from control.provisioning.activities import ProvisionActivities

TASK_QUEUE = "provisioning"
REASON_CHARS = 500

SHORT = dict(start_to_close_timeout=timedelta(seconds=30), retry_policy=RetryPolicy(maximum_attempts=5))


def _root_message(err: BaseException) -> str:
    while getattr(err, "cause", None) is not None:
        err = err.cause
    return getattr(err, "message", None) or str(err)


@workflow.defn
class ProvisionInstance:
    @workflow.run
    async def run(self, instance_id: str) -> str:
        try:
            await workflow.execute_activity_method(ProvisionActivities.reserve_endpoint, instance_id, **SHORT)
            await workflow.execute_activity_method(
                ProvisionActivities.create_instance, instance_id,
                start_to_close_timeout=timedelta(minutes=10),
                heartbeat_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(maximum_attempts=3),
            )
            await workflow.execute_activity_method(
                ProvisionActivities.wait_healthy, instance_id,
                schedule_to_close_timeout=timedelta(minutes=5),
                retry_policy=RetryPolicy(initial_interval=timedelta(seconds=2), maximum_interval=timedelta(seconds=10)),
            )
            await workflow.execute_activity_method(ProvisionActivities.push_release, instance_id, **SHORT)
        except ActivityError as e:
            reason = _root_message(e)[:REASON_CHARS]
            await workflow.execute_activity_method(ProvisionActivities.mark_status, args=[instance_id, "error", reason],
                                                   **SHORT)
            return "error"
        await workflow.execute_activity_method(ProvisionActivities.mark_status, args=[instance_id, "running", None],
                                               **SHORT)
        return "running"
