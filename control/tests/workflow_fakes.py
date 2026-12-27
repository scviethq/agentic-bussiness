"""Activity giả cho test workflow: ghi lại thứ tự gọi, cho hỏng theo ý."""
from temporalio import activity


class Fakes:
    """calls: các bước đã gọi. fail["tên bước"] = lỗi, hoặc hàm nhận tham số của bước và trả lỗi hay None."""

    def __init__(self, status="running", bundle_version="old", args=None, fail=None, current=True):
        self.calls: list[str] = []
        self.finished: tuple | None = None
        self.changes: dict = {}
        self.operation = {"status": status, "bundle_version": bundle_version, "args": args or {}} if current else None
        self.fail = fail or {}

    def _step(self, name: str, text: str, *args) -> None:
        self.calls.append(text)
        error = self.fail.get(name)
        if callable(error):
            error = error(*args)
        if error is not None:
            raise error

    def all(self) -> list:
        fakes = self

        @activity.defn(name="load_operation")
        async def load_operation(instance_id: str, operation: str) -> dict | None:
            return fakes.operation

        @activity.defn(name="reserve_endpoint")
        async def reserve_endpoint(instance_id: str) -> str:
            fakes._step("reserve", "reserve")
            return "http://127.0.0.1:20000"

        @activity.defn(name="create_instance")
        async def create_instance(instance_id: str) -> None:
            fakes._step("create", "create")

        @activity.defn(name="wait_healthy")
        async def wait_healthy(instance_id: str) -> None:
            fakes._step("healthy", "healthy")

        @activity.defn(name="push_release")
        async def push_release(instance_id: str) -> int:
            fakes._step("push", "push")
            return 1

        @activity.defn(name="backup_instance")
        async def backup_instance(instance_id: str, label: str) -> str:
            fakes._step("backup", f"backup:{label}")
            return f"20261227T100000Z-{label}.sql.gz"

        @activity.defn(name="stop_instance")
        async def stop_instance(instance_id: str) -> None:
            fakes._step("stop", "stop")

        @activity.defn(name="finish_operation")
        async def finish_operation(instance_id: str, operation: str, status: str, reason: str | None,
                                   changes: dict) -> None:
            fakes.calls.append(f"finish:{status}")
            fakes.finished, fakes.changes = (status, reason), changes

        return [load_operation, reserve_endpoint, create_instance, wait_healthy, push_release,
                backup_instance, stop_instance, finish_operation]
