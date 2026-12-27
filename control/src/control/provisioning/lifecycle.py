"""Workflow của các thao tác trên bản chạy đã có: tạm dừng, nâng cấp, khôi phục, gỡ, xóa hẳn.

Quy tắc chung: sao lưu trước khi đụng tới bản đang chạy; sao lưu hỏng thì dừng lại, bản chạy giữ nguyên.
"""
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ChildWorkflowError, WorkflowAlreadyStartedError

with workflow.unsafe.imports_passed_through():
    from control.provisioning.activities import ProvisionActivities
    from control.provisioning.workflow import SHORT, create, finish, load, root_message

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


async def backup_if_possible(instance_id: str, operation: str, label: str) -> None:
    """Bản chạy đang lỗi có thể không sao lưu được nữa: ghi lại rồi đi tiếp."""
    try:
        await backup(instance_id, label)
    except ActivityError as e:
        await workflow.execute_activity_method(
            ProvisionActivities.note,
            args=["instance.backup_failed", {"operation": operation, "reason": root_message(e)}, instance_id], **SHORT)


async def destroy(instance_id: str, *, remove_data: bool) -> None:
    await workflow.execute_activity_method(ProvisionActivities.destroy_instance, args=[instance_id, remove_data], **LONG)


@workflow.defn
class RemoveInstance:
    """Gỡ phần mềm, giữ dữ liệu, bản sao lưu và mật khẩu để dựng lại được."""

    @workflow.run
    async def run(self, instance_id: str, operation: str) -> str:
        before = await load(instance_id, operation)
        if before is None:
            return "stale"
        status = before["status"]
        if status == "error":
            await backup_if_possible(instance_id, operation, "go")
        elif status == "running":
            try:
                await backup(instance_id, "go")
            except ActivityError as e:
                return await finish(instance_id, operation, status,
                                    f"Chưa gỡ vì không sao lưu được. {root_message(e)}")
        try:
            await destroy(instance_id, remove_data=False)
        except ActivityError as e:
            if status == "running":
                status = await status_after_failure(instance_id)
            return await finish(instance_id, operation, status, f"Chưa gỡ được. {root_message(e)}")
        return await finish(instance_id, operation, "removed", removed_at=workflow.now().isoformat())


@workflow.defn
class PurgeInstance:
    @workflow.run
    async def run(self, instance_id: str, operation: str) -> str:
        if await load(instance_id, operation) is None:
            return "stale"
        try:
            await destroy(instance_id, remove_data=True)
        except ActivityError as e:
            return await finish(instance_id, operation, "removed", f"Chưa xóa hẳn được. {root_message(e)}")
        return await finish(instance_id, operation, "removed", purged_at=workflow.now().isoformat())


async def bring_up(instance_id: str, version: str, *, give_up_early: bool = False) -> None:
    await create(instance_id, version, give_up_early=give_up_early)
    await workflow.execute_activity_method(
        ProvisionActivities.wait_version, args=[instance_id, version],
        schedule_to_close_timeout=timedelta(minutes=5),
        retry_policy=RetryPolicy(initial_interval=timedelta(seconds=2), maximum_interval=timedelta(seconds=10)))


@workflow.defn
class UpgradeInstance:
    """Lùi bản chỉ lùi phần mềm. Dữ liệu khách nhập trong lúc nâng cấp không mất."""

    @workflow.run
    async def run(self, instance_id: str, operation: str) -> str:
        before = await load(instance_id, operation)
        if before is None:
            return "stale"
        old, new = before["bundle_version"], before["args"]["target"]
        try:
            backup_name = await backup(instance_id, "nang-cap")
        except ActivityError as e:
            await finish(instance_id, operation, "running", f"Chưa nâng cấp vì không sao lưu được. {root_message(e)}")
            return "skipped"
        try:
            await bring_up(instance_id, new, give_up_early=True)
        except ActivityError as e:
            problem = root_message(e)
        else:
            await finish(instance_id, operation, "running", bundle_version=new)
            return "upgraded"
        try:
            await bring_up(instance_id, old)
        except ActivityError:
            await finish(instance_id, operation, "error",
                         f"Nâng lên {new} không được, lùi về {old} cũng không được. "
                         f"Bản sao lưu ngay trước khi nâng: {backup_name}. {problem}")
            return "error"
        await finish(instance_id, operation, "running",
                     f"Nâng lên {new} không được, đã lùi về {old}. {problem}")
        return "rolled_back"


@workflow.defn
class UpgradeFleet:
    """Nâng lần lượt; bản đầu tiên là bản thử. Dừng ở bản đầu tiên không nâng được, để lỗi không lan ra cả nhóm."""

    @workflow.run
    async def run(self, slugs: list[str], target: str) -> dict:
        upgraded: list[str] = []
        passed_over: list[str] = []
        stopped_at, result = None, "upgraded"
        for slug in slugs:
            instance_id = await workflow.execute_activity_method(ProvisionActivities.begin_upgrade, args=[slug, target],
                                                                 **SHORT)
            if instance_id is None:
                passed_over.append(slug)
                continue
            try:
                result = await workflow.execute_child_workflow(
                    UpgradeInstance.run, args=[instance_id, "upgrade"], id=f"op-{instance_id}",
                    parent_close_policy=workflow.ParentClosePolicy.ABANDON)
            except (ChildWorkflowError, WorkflowAlreadyStartedError):
                result = "unknown"
            if result != "upgraded":
                stopped_at = slug
                break
            upgraded.append(slug)
        outcome = {"upgraded": upgraded, "passed_over": passed_over, "stopped_at": stopped_at, "result": result,
                   "untouched": slugs[slugs.index(stopped_at) + 1:] if stopped_at else []}
        await workflow.execute_activity_method(
            ProvisionActivities.note,
            args=["fleet.stopped" if stopped_at else "fleet.finished", {**outcome, "target": target}], **SHORT)
        return outcome
