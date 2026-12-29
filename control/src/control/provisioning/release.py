"""Gửi một bản phát hành tới bản chạy đang chạy. Không dựng lại container nào: bản mới có hiệu lực ngay khi được nhận."""
from temporalio import workflow
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from control.provisioning.activities import ProvisionActivities
    from control.provisioning.workflow import SHORT, finish, load, root_message


@workflow.defn
class PublishRelease:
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
