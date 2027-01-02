from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from deploy_driver.versions import numbers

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
    """Lệnh triển khai thất bại. reason: tối đa 500 ký tự cuối của đầu ra lỗi. code: mã thoát của lệnh, nếu có."""

    def __init__(self, reason: str, code: int | None = None):
        super().__init__(reason)
        self.reason = reason
        self.code = code


class RestoreRefused(DriverError):
    """Không khôi phục được và CSDL hiện tại chưa bị đụng."""


class Untouched(DriverError):
    """Không đưa được phiên bản mới lên, và bản đang chạy còn nguyên."""


def compose_for(bundle_dir: Path, version: str) -> Path:
    """File compose đi cùng phiên bản này. older/<phiên bản>.yaml dùng cho phiên bản đó và mọi bản trước nó."""
    want = numbers(version)
    older = sorted(((numbers(p.stem), p) for p in (bundle_dir / "older").glob("*.yaml")), key=lambda x: x[0] or ())
    return next((p for n, p in older if want is not None and n is not None and n >= want), bundle_dir / "compose.yaml")


@dataclass(frozen=True)
class BackupInfo:
    """Tên file mang luôn thời điểm và nhãn: <yyyymmddTHHMMSSZ>[-<nhãn>].sql.gz"""

    name: str
    size: int


class DeployDriver(Protocol):
    def create(self, spec: InstanceSpec, beat: Callable[[], None] = lambda: None) -> None:
        """Dựng hoặc cập nhật bản chạy. Chạy lại được nhiều lần; tự sinh bí mật; gọi beat() ít nhất mỗi 5 giây."""
        ...

    def status(self, project: str) -> Status: ...

    def holds_port(self, project: str, port: int) -> bool:
        """Port này có đang do chính bản chạy của project mở không."""
        ...

    def stop(self, project: str, beat: Callable[[], None] = lambda: None) -> None:
        """Dừng bản chạy, giữ dữ liệu và bí mật. create() chạy lại được."""
        ...

    def destroy(self, project: str, *, remove_data: bool, beat: Callable[[], None] = lambda: None) -> None: ...

    def backup(self, project: str, label: str, beat: Callable[[], None] = lambda: None,
               keep: str | None = None) -> str:
        """Sao lưu ngay, trả tên file. keep: bản sao lưu cũ không được dọn đi trong lần này."""
        ...

    def list_backups(self, project: str) -> list[BackupInfo]:
        """Mới nhất trước."""
        ...

    def restore(self, project: str, name: str, beat: Callable[[], None] = lambda: None) -> None:
        """Thay CSDL bằng bản sao lưu. raise RestoreRefused khi CSDL hiện tại chưa bị đụng."""
        ...
