"""Cấp port 127.0.0.1 cho bản chạy trên máy cục bộ."""
import socket
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from control.models import Instance


class NoFreePort(RuntimeError):
    """Hết port trống trong khoảng được cấp."""


def is_port_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def allocate_port(session: Session, instance_id: UUID, port_range: tuple[int, int], *, own_running: bool = False) -> int:
    """Trả port của bản chạy, cấp mới khi cần. Ghi vào session (flush); bên gọi commit.

    own_running: bên gọi truyền driver.holds_port(project, port), để port đang bận vì chính bản chạy này không bị
    coi là bị chiếm. Không dùng driver.status: db và api có thể đang chạy trong khi web chưa lên vì port bị chiếm.
    """
    inst = session.get(Instance, instance_id, with_for_update=True)
    if inst is None:
        raise LookupError(f"Không có instance {instance_id}")
    if inst.port is not None and (own_running or is_port_free(inst.port)):
        return inst.port

    taken = inst.port  # có port mà đang bị tiến trình khác chiếm: cấp port khác
    used = set(session.scalars(sa.select(Instance.port).where(Instance.port.is_not(None), Instance.id != inst.id)))
    lo, hi = port_range
    for port in range(lo, hi + 1):
        if port in used or port == taken or not is_port_free(port):
            continue
        try:
            with session.begin_nested():
                inst.port = port
                session.flush()
        except IntegrityError:
            session.refresh(inst)
            continue
        return port
    raise NoFreePort(f"Hết port trống trong khoảng {lo}–{hi}")
