"""Những thứ luồng ngồi chờ: việc của người, hồ sơ duyệt, sự kiện.

Kết quả luôn được quyết ở CSDL, dưới khóa dòng: người bấm hay hết hạn, ai ghi trước thì thắng. Luồng chỉ được nhắc là
"có gì đó xong rồi" và vào đây đọc.
"""

from __future__ import annotations

import sqlalchemy as sa
from core.flow import Outcome

TASK, APPROVAL, EVENT = "task", "approval", "event_wait"  # cũng là tên bảng


def look(c: sa.Connection, kind: str, row_id: str, close: str | None = None) -> Outcome | None:
    """Kết quả đã có, hoặc None. `close` là đóng lại với trạng thái đó nếu chưa ai xử lý."""
    return {TASK: _task, APPROVAL: _approval, EVENT: _event}[kind](c, row_id, close)


def lock_run_of_task(c: sa.Connection, task_id: str) -> None:
    """Ai đụng tới một việc cũng khóa hồ sơ trước, việc sau; ngược nhau thì hai bên khóa chéo."""
    c.execute(sa.text("SELECT 1 FROM runtime.workflow_run WHERE id = (SELECT run_id FROM runtime.task WHERE id = :i) FOR UPDATE"), {"i": task_id})


def _task(c: sa.Connection, row_id: str, close: str | None) -> Outcome | None:
    lock_run_of_task(c, row_id)
    row = c.execute(sa.text("SELECT run_id, kind, status, done_by, data FROM runtime.task WHERE id = :i FOR UPDATE"), {"i": row_id}).mappings().one()
    status = row["status"]
    if status == "open":
        if close is None:
            return None
        status = close
    c.execute(sa.text("UPDATE runtime.task SET status = :s, seen_at = now() WHERE id = :i"), {"s": status, "i": row_id})
    if row["kind"] != "stuck":
        return Outcome(status, row["data"] or {}, row["done_by"])
    c.execute(sa.text("UPDATE runtime.workflow_run SET status = 'running', reason = NULL WHERE id = :r AND status = 'exception'"), {"r": row["run_id"]})
    if status != "done":
        return Outcome(status)
    return Outcome(row["data"]["action"], row["data"]["data"], row["done_by"], row["data"]["reason"])


def _approval(c: sa.Connection, row_id: str, close: str | None) -> Outcome | None:
    row = c.execute(sa.text("SELECT status, decisions FROM runtime.approval WHERE id = :i FOR UPDATE"), {"i": row_id}).mappings().one()
    status = row["status"]
    if status == "open":
        if close is None:
            return None
        status = close
    c.execute(sa.text("UPDATE runtime.approval SET status = :s, seen_at = now() WHERE id = :i"), {"s": status, "i": row_id})
    last = row["decisions"][-1] if row["decisions"] and status not in ("expired", "cancelled") else {}
    return Outcome(status, {}, last.get("by"), last.get("reason"))


def _event(c: sa.Connection, row_id: str, close: str | None) -> Outcome | None:
    row = c.execute(sa.text("SELECT w.event_id, e.payload FROM runtime.event_wait w LEFT JOIN runtime.event e ON e.id = w.event_id "
                            "WHERE w.id = :i FOR UPDATE OF w"), {"i": row_id}).mappings().one()
    if row["event_id"] is None and close is None:
        return None
    c.execute(sa.text("UPDATE runtime.event_wait SET seen_at = now() WHERE id = :i"), {"i": row_id})
    return Outcome("received", row["payload"]) if row["event_id"] else Outcome(close)


def lock_event(c: sa.Connection, name: str) -> None:
    """Bên nhận sự kiện và bên bắt đầu chờ phải lần lượt; nếu không, hai bên có thể cùng không thấy nhau."""
    c.execute(sa.text("SELECT pg_advisory_xact_lock(hashtextextended(:n, 1))"), {"n": name})
