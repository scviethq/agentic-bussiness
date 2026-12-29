"""Hai loại ghi chép: từng bước của một hồ sơ, và nhật ký ai làm gì (chỉ thêm, không sửa)."""

from __future__ import annotations

import json
from typing import Any

import sqlalchemy as sa


def as_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def add(conn: sa.Connection, run_id: str, step: str | None, visit: int | None, kind: str, **data: Any) -> None:
    conn.execute(sa.text("INSERT INTO runtime.trace_step (run_id, step, visit, kind, data) VALUES (:r, :s, :v, :k, CAST(:d AS jsonb))"),
                 {"r": run_id, "s": step, "v": visit, "k": kind, "d": as_json(data)})


def audit(conn: sa.Connection, actor: str, action: str, **data: Any) -> None:
    conn.execute(sa.text("INSERT INTO audit.entry (actor, action, data) VALUES (:u, :a, CAST(:d AS jsonb))"),
                 {"u": actor, "a": action, "d": as_json(data)})
