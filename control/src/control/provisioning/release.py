"""Gửi bản phát hành, và chạy thử một đơn trên bản chạy. Không dựng lại container nào."""
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from control.provisioning.activities import ProvisionActivities
    from control.provisioning.workflow import SHORT, finish, load, root_message


@workflow.defn
class PublishRelease:
    """Bản mới có hiệu lực ngay khi bản chạy nhận."""

    @workflow.run
    async def run(self, instance_id: str, operation: str) -> str:
        before = await load(instance_id, operation)
        if before is None:
            return "stale"
        try:
            await workflow.execute_activity_method(ProvisionActivities.push_release, instance_id, **SHORT)
        except ActivityError as e:
            version, running = before["args"]["version"], before["args"]["running"]
            return await finish(instance_id, operation, "running",
                                f"Chưa gửi được bản {version}, bản chạy vẫn dùng bản {running}. {root_message(e)}")
        return await finish(instance_id, operation, "running")


@workflow.defn
class RunTrial:
    @workflow.run
    async def run(self, instance_id: str, workflow_id: str, values: dict) -> dict:
        try:
            got = await workflow.execute_activity_method(
                ProvisionActivities.run_trial, args=[instance_id, workflow_id, values],
                start_to_close_timeout=timedelta(seconds=54), retry_policy=RetryPolicy(maximum_attempts=1))
        except ActivityError as e:
            return {"problem": root_message(e)}
        return {**got, "problem": None}
