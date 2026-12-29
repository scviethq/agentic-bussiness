"""Activity giả cho test workflow: ghi lại thứ tự gọi, cho hỏng theo ý."""
from temporalio import activity


class Fakes:
    """calls: các bước đã gọi. fail["tên bước"] = lỗi, hoặc hàm nhận tham số của bước và trả lỗi hay None."""

    def __init__(self, status="running", bundle_version="old", args=None, fail=None, current=True, not_ready=(), state="running"):
        self.calls: list[str] = []
        self.finished: tuple | None = None
        self.changes: dict = {}
        self.operation = {"status": status, "bundle_version": bundle_version, "args": args or {}} if current else None
        self.fail = fail or {}
        self.not_ready = set(not_ready)
        self.begun: list[str] = []
        self.state = state
        self.marks: list[dict] = []
        self.finish_failures = 0
        self.notes: list[tuple[str, dict]] = []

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
        async def create_instance(instance_id: str, bundle_version: str | None = None) -> None:
            fakes._step("create", f"create:{bundle_version}" if bundle_version else "create", bundle_version)

        @activity.defn(name="destroy_instance")
        async def destroy_instance(instance_id: str, remove_data: bool) -> None:
            fakes._step("destroy", f"destroy:{'data' if remove_data else 'keep'}")

        @activity.defn(name="instance_state")
        async def instance_state(instance_id: str) -> str:
            return fakes.state

        @activity.defn(name="check_running")
        async def check_running(instance_id: str) -> None:
            if error := fakes.fail.get("alive"):
                raise error

        @activity.defn(name="mark")
        async def mark(instance_id: str, operation: str, args: dict) -> None:
            fakes.marks.append(args)
            fakes.operation["args"].update(args)

        @activity.defn(name="restore_instance")
        async def restore_instance(instance_id: str, name: str) -> None:
            fakes._step("restore", f"restore:{name}")

        @activity.defn(name="list_backups")
        async def list_backups(instance_id: str) -> list[dict]:
            fakes._step("list", "list")
            return [{"name": "20261227T100000Z.sql.gz", "size": 5}]

        @activity.defn(name="wait_version")
        async def wait_version(instance_id: str, bundle_version: str, rolled_back: bool = False) -> None:
            fakes._step("version", f"version:{bundle_version}" + (":rolled_back" if rolled_back else ""),
                        bundle_version)

        @activity.defn(name="begin_upgrade")
        async def begin_upgrade(slug: str, target: str) -> str | None:
            if slug in fakes.not_ready:
                return None
            fakes.begun.append(slug)
            return f"id-{slug}"

        @activity.defn(name="note")
        async def note(action: str, data: dict, instance_id: str | None = None) -> None:
            fakes.notes.append((action, data))

        @activity.defn(name="wait_healthy")
        async def wait_healthy(instance_id: str) -> None:
            fakes._step("healthy", "healthy")

        @activity.defn(name="push_release")
        async def push_release(instance_id: str) -> int:
            fakes._step("push", "push")
            return 1

        @activity.defn(name="run_trial")
        async def run_trial(instance_id: str, workflow_id: str, values: dict) -> dict:
            fakes._step("trial", "trial")
            return {"status": "done", "lines": [], "echo": [workflow_id, values]}

        @activity.defn(name="backup_instance")
        async def backup_instance(instance_id: str, label: str, keep: str | None = None) -> str:
            fakes._step("backup", f"backup:{label}" + (f":keep={keep}" if keep else ""), instance_id, label)
            return f"20261227T100000Z-{label}.sql.gz"

        @activity.defn(name="stop_instance")
        async def stop_instance(instance_id: str) -> None:
            fakes._step("stop", "stop")

        @activity.defn(name="finish_operation")
        async def finish_operation(instance_id: str, operation: str, status: str, reason: str | None,
                                   changes: dict) -> None:
            if fakes.finish_failures:
                fakes.finish_failures -= 1
                raise RuntimeError("CSDL trung tâm chưa trả lời")
            fakes.calls.append(f"finish:{status}")
            fakes.finished, fakes.changes = (status, reason), changes

        return [load_operation, reserve_endpoint, create_instance, wait_healthy, push_release,
                backup_instance, stop_instance, destroy_instance, wait_version, begin_upgrade, note,
                restore_instance, list_backups, instance_state, check_running, mark, finish_operation,
                run_trial]
