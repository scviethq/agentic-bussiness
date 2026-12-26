from typing import Protocol


class AlreadyRunning(Exception):
    """Workflow cấp phát cho bản chạy này đang chạy."""


class ProvisionStarter(Protocol):
    def start_provision(self, instance_id: str) -> None:
        """Bắt đầu workflow cấp phát; raise AlreadyRunning nếu nó đang chạy."""
        ...
