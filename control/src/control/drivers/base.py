from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

Status = Literal["running", "unhealthy", "stopped", "missing"]


@dataclass(frozen=True)
class InstanceSpec:
    project: str
    instance_id: str
    business_name: str
    port: int | None
    bundle_version: str
    release_public_keys: tuple[str, ...]
    image_prefix: str = "agentic"
    url: str | None = None


class DriverError(Exception):
    """Lệnh triển khai thất bại. reason: tối đa 500 ký tự cuối của đầu ra lỗi."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class DeployDriver(Protocol):
    def create(self, spec: InstanceSpec, beat: Callable[[], None] = lambda: None) -> None:
        """Dựng hoặc cập nhật bản chạy. Chạy lại được nhiều lần; tự sinh bí mật; gọi beat() ít nhất mỗi 5 giây."""
        ...

    def status(self, project: str) -> Status: ...

    def holds_port(self, project: str, port: int) -> bool:
        """Port này có đang do chính bản chạy của project mở không."""
        ...

    def destroy(self, project: str, *, remove_data: bool) -> None: ...
