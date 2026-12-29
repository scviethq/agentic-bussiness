"""Workflow của các thao tác trên bản chạy đã có: tạm dừng, nâng cấp, khôi phục, gỡ, xóa hẳn.

Quy tắc chung: sao lưu trước khi đụng tới bản đang chạy; sao lưu hỏng thì dừng lại, bản chạy giữ nguyên.
"""
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ChildWorkflowError, WorkflowAlreadyStartedError

with workflow.unsafe.imports_passed_through():
    from control.provisioning.activities import ProvisionActivities
    from control.provisioning.workflow import (
        SHORT,
        UNTIL_DONE,
        create,
        docker_step,
        finish,
        load,
        root_message,
        wait_and_push,
    )

LONG = dict(start_to_close_timeout=timedelta(minutes=30), retry_policy=RetryPolicy(maximum_attempts=3))


async def backup(instance_id: str, label: str, keep: str | None = None) -> str:
    return await docker_step(ProvisionActivities.backup_instance, [instance_id, label, keep], **LONG)


async def status_after_failure(instance_id: str) -> str:
    """Chỉ ghi "đang chạy" khi mọi dịch vụ còn chạy thật. Ghi nhầm thì trang không có nút Thử lại để cứu."""
    try:
        await workflow.execute_activity_method(
            ProvisionActivities.check_running, instance_id,
            start_to_close_timeout=timedelta(seconds=30),
            schedule_to_close_timeout=timedelta(seconds=90),  # trạng thái từ Coolify có thể cũ tới một phút
            retry_policy=RetryPolicy(initial_interval=timedelta(seconds=2), maximum_interval=timedelta(seconds=10)))
    except ActivityError:
        return "error"
    return "running"


async def driver_state(instance_id: str) -> str | None:
    """Trạng thái thật trên server. Workflow có thể đang chạy lại sau khi lần trước đã làm xong mà chưa kịp ghi."""
    try:
        return await workflow.execute_activity_method(ProvisionActivities.instance_state, instance_id, **SHORT)
    except ActivityError:
        return None


@workflow.defn
class PauseInstance:
    @workflow.run
    async def run(self, instance_id: str, operation: str) -> str:
        if await load(instance_id, operation) is None:
            return "stale"
        if await driver_state(instance_id) == "stopped":
            return await finish(instance_id, operation, "paused")
        try:
            await backup(instance_id, "tam-dung")
        except ActivityError as e:
            return await finish(instance_id, operation, await status_after_failure(instance_id),
                                f"Chưa tạm dừng vì không sao lưu được. {root_message(e)}")
        try:
            await docker_step(ProvisionActivities.stop_instance, [instance_id], **LONG)
        except ActivityError as e:
            return await finish(instance_id, operation, await status_after_failure(instance_id),
                                f"Chưa tạm dừng được. {root_message(e)}")
        return await finish(instance_id, operation, "paused")


async def backup_if_possible(instance_id: str, operation: str, label: str, keep: str | None = None) -> str | None:
    """Bản chạy đang lỗi có thể không sao lưu được nữa: ghi lại rồi đi tiếp."""
    try:
        return await backup(instance_id, label, keep)
    except ActivityError as e:
        await workflow.execute_activity_method(
            ProvisionActivities.note,
            args=["instance.backup_failed", {"operation": operation, "reason": root_message(e)}, instance_id], **UNTIL_DONE)
        return None


async def destroy(instance_id: str, *, remove_data: bool) -> None:
    await docker_step(ProvisionActivities.destroy_instance, [instance_id, remove_data], **LONG)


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
        elif status == "running" and await driver_state(instance_id) != "missing":
            try:
                await backup(instance_id, "go")
            except ActivityError as e:
                return await finish(instance_id, operation, await status_after_failure(instance_id),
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


async def bring_up(instance_id: str, version: str, *, rolled_back: bool = False) -> None:
    await create(instance_id, version, give_up_early=not rolled_back)
    await workflow.execute_activity_method(
        ProvisionActivities.wait_version, args=[instance_id, version, rolled_back],
        start_to_close_timeout=timedelta(seconds=30), schedule_to_close_timeout=timedelta(minutes=5),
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
            await finish(instance_id, operation, await status_after_failure(instance_id),
                         f"Chưa nâng cấp vì không sao lưu được. {root_message(e)}")
            return "skipped"
        try:
            await bring_up(instance_id, new)
        except ActivityError as e:
            problem = root_message(e)
            if getattr(e.cause, "type", None) == "Untouched":
                await finish(instance_id, operation, "running",
                             f"Chưa nâng lên {new} được, bản chạy vẫn ở {old}. {problem}")
                return "skipped"
        else:
            await finish(instance_id, operation, "running", bundle_version=new)
            return "upgraded"
        try:
            await bring_up(instance_id, old, rolled_back=True)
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
                                                                 **UNTIL_DONE)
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
            args=["fleet.stopped" if stopped_at else "fleet.finished", {**outcome, "target": target}], **UNTIL_DONE)
        return outcome


@workflow.defn
class RestoreInstance:
    """Thay CSDL bằng một bản sao lưu, rồi đưa CSDL cũ đó lên đúng phiên bản phần mềm và bản phát hành đang dùng."""

    @workflow.run
    async def run(self, instance_id: str, operation: str) -> str:
        before = await load(instance_id, operation)
        if before is None:
            return "stale"
        status, args = before["status"], before["args"]
        name, safety = args["backup"], args.get("safety")
        try:
            # Đã thay CSDL ở lần chạy trước thì không thay nữa: khách có thể đã nhập thêm dữ liệu.
            if not args.get("restored"):
                if status == "error":
                    safety = await backup_if_possible(instance_id, operation, "khoi-phuc", keep=name)
                else:
                    try:
                        safety = await backup(instance_id, "khoi-phuc", keep=name)
                    except ActivityError as e:
                        return await finish(instance_id, operation, await status_after_failure(instance_id),
                                            f"Chưa khôi phục vì không sao lưu được. {root_message(e)}")
                await docker_step(
                    ProvisionActivities.restore_instance, [instance_id, name],
                    start_to_close_timeout=timedelta(minutes=30),
                    retry_policy=RetryPolicy(maximum_attempts=3, non_retryable_error_types=["RestoreRefused"]))
                await workflow.execute_activity_method(
                    ProvisionActivities.mark, args=[instance_id, operation, {"restored": True, "safety": safety}],
                    **UNTIL_DONE)
            await create(instance_id)
            await wait_and_push(instance_id)
        except ActivityError as e:
            if getattr(e.cause, "type", None) == "RestoreRefused":  # CSDL đang dùng chưa bị đụng tới
                return await finish(instance_id, operation, status, root_message(e))
            return await finish(instance_id, operation, "error",
                                f"Khôi phục chưa xong. Bản sao lưu ngay trước đó: {safety or 'không có'}. "
                                f"{root_message(e)}")
        return await finish(instance_id, operation, "running")


@workflow.defn
class ListBackups:
    @workflow.run
    async def run(self, instance_id: str) -> dict:
        try:
            found = await workflow.execute_activity_method(
                ProvisionActivities.list_backups, instance_id, start_to_close_timeout=timedelta(seconds=25),
                retry_policy=RetryPolicy(maximum_attempts=2))
        except ActivityError as e:
            return {"backups": [], "problem": root_message(e)}
        return {"backups": found, "problem": None}
