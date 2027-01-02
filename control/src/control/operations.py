"""Mỗi bản chạy chỉ có một thao tác tại một thời điểm. Cột operation là NULL khi rảnh."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from control.drivers.site import why_not
from control.models import Instance, Server

# Thao tác đưa phần mềm và dữ liệu lên server: chỉ được làm ở server đặt tại Việt Nam (K14).
NEEDS_VIETNAM = {"provision", "resume", "upgrade", "restore", "release"}
STATUS_DURING = {"provision": "provisioning", "resume": "provisioning", "upgrade": "upgrading"}

VERBS = {"provision": "tạo", "pause": "tạm dừng", "resume": "chạy lại", "upgrade": "nâng cấp",
         "restore": "khôi phục", "remove": "gỡ", "purge": "xóa hẳn", "release": "phát hành"}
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
    server = session.get(Server, inst.server_key)
    if operation in NEEDS_VIETNAM and server.country != "VN":
        raise HTTPException(422, f"Server {server.name} đặt ngoài Việt Nam ({server.country}), không phát hành được: "
                                 "dữ liệu cá nhân phải ở trong nước")
    if server.driver == "site" and (problem := why_not(server)):
        raise HTTPException(409, problem)
    inst.operation, inst.operation_args = operation, args or {}
    inst.status, inst.status_reason = STATUS_DURING.get(operation, inst.status), None
