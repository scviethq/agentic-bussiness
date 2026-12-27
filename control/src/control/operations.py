"""Mỗi bản chạy chỉ có một thao tác tại một thời điểm. Cột operation là NULL khi rảnh."""
import re

from fastapi import HTTPException
from sqlalchemy.orm import Session

from control.models import Instance, Server

# Thao tác đưa phần mềm và dữ liệu lên server: chỉ được làm ở server đặt tại Việt Nam (K14).
NEEDS_VIETNAM = {"provision", "resume", "upgrade", "restore"}
STATUS_DURING = {"provision": "provisioning", "resume": "provisioning", "upgrade": "upgrading"}

VERBS = {"provision": "tạo", "pause": "tạm dừng", "resume": "chạy lại", "upgrade": "nâng cấp",
         "restore": "khôi phục", "remove": "gỡ", "purge": "xóa hẳn"}
STATUS_WORDS = {"draft": "là bản nháp", "provisioning": "được tạo", "running": "chạy", "upgrading": "được nâng cấp",
                "paused": "tạm dừng", "removed": "ở trạng thái đã gỡ", "error": "bị lỗi"}


def lock_idle(session: Session, inst: Instance) -> None:
    """Khóa dòng rồi đọc lại; đang có thao tác thì 409."""
    session.refresh(inst, with_for_update=True)
    if inst.operation is not None:
        raise HTTPException(409, "Đang có thao tác khác trên bản chạy này")


def begin_operation(session: Session, inst: Instance, operation: str, *, allowed: set[str],
                    args: dict | None = None) -> None:
    """Nhận bản chạy cho một thao tác. Bên gọi commit rồi mới gọi starter."""
    lock_idle(session, inst)
    if inst.status not in allowed:
        raise HTTPException(409, f"Không {VERBS[operation]} được khi bản chạy đang {STATUS_WORDS[inst.status]}")
    if operation in NEEDS_VIETNAM:
        server = session.get(Server, inst.server_key)
        if server.country != "VN":
            raise HTTPException(422, f"Server {server.name} đặt ngoài Việt Nam ({server.country}), không phát hành được: "
                                     "dữ liệu cá nhân phải ở trong nước")
    inst.operation, inst.operation_args = operation, args or {}
    inst.status, inst.status_reason = STATUS_DURING.get(operation, inst.status), None


def _numbers(version: str) -> tuple[int, ...] | None:
    if not re.fullmatch(r"\d+(\.\d+)*", version):
        return None
    parts = [int(x) for x in version.split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_newer(target: str, current: str) -> bool:
    """Nâng cấp chỉ đi tới. Phiên bản đặt tên bằng chữ thì không so được thứ tự, chỉ biết khác nhau."""
    a, b = _numbers(target), _numbers(current)
    return target != current if a is None or b is None else a > b
