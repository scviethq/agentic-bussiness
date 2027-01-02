"""Kết nối tới phần mềm nguồn: địa chỉ, tài khoản, khóa đã mã hóa, và lần kiểm tra gần nhất."""
from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from dataclasses import asdict, dataclass

import sqlalchemy as sa
from adapters import SourceDown, SourceRefused
from adapters.odoo import Login, Odoo, OdooAdapter
from core.catalog import load_catalog
from login import Box

from . import trace
from .releases import NoRelease, current

RECHECK_EVERY = 60.0
log = logging.getLogger(__name__)
KEEP_SECONDS = 600  # sau đó hỏi lại Odoo có những trường nào, tài khoản xem được công ty nào


@dataclass(frozen=True)
class Saved:
    login: Login | None  # None: khóa không mở được, ví dụ vừa khôi phục sang server khác
    row: dict


def _about(system_id: str, url: str, database: str, login: str) -> str:
    return "connection:" + json.dumps([system_id, url, database, login])


def save(c: sa.Connection, box: Box, system_id: str, login: Login) -> None:
    c.execute(sa.text("INSERT INTO registry.connection (system_id, url, database, login, key_sealed) VALUES (:s, :u, :d, :l, :k) "
                      "ON CONFLICT (system_id) DO UPDATE SET url = :u, database = :d, login = :l, key_sealed = :k, key_set_at = now(), checked_at = NULL, findings = NULL, write_on_at = NULL, write_on_by = NULL"),
              {"s": system_id, "u": login.url, "d": login.database, "l": login.user,
               "k": box.seal(login.key, _about(system_id, login.url, login.database, login.user))})


def load(c: sa.Connection, box: Box, system_id: str) -> Saved | None:
    row = c.execute(sa.text("SELECT * FROM registry.connection WHERE system_id = :s"), {"s": system_id}).mappings().one_or_none()
    if row is None:
        return None
    key = box.open(row["key_sealed"], _about(system_id, row["url"], row["database"], row["login"]))
    return Saved(key and Login(row["url"], row["database"], row["login"], key), dict(row))


def holds(doc: dict, system_id: str) -> dict[str, dict]:
    """Loại dữ liệu bản thiết kế lấy ở phần mềm này → các trường công ty khai riêng."""
    out: dict[str, dict] = {}
    for m in doc["module_instances"].values():
        for entity, d in m.get("data", {}).items():
            if d.get("system_id", m["system_id"]) == system_id:
                out[entity] = out.get(entity, {}) | d.get("fields", {})
    return out


class Connections:
    """Các kết nối đang mở của một bản chạy. Đổi địa chỉ, khóa hay bản phát hành thì lần đọc kế tiếp dùng cái mới."""

    def __init__(self, engine: sa.Engine, box: Box):
        self.engine, self.box = engine, box
        self._open: dict[str, tuple[float, Login, Odoo]] = {}
        self._lock = threading.Lock()

    def odoo(self, system_id: str) -> Odoo | None:
        with self.engine.connect() as c:
            saved = load(c, self.box, system_id)
        if saved is None or saved.login is None:
            return None
        with self._lock:
            opened, login, odoo = self._open.get(system_id, (0.0, None, None))
            if odoo is None or login != saved.login or time.monotonic() - opened > KEEP_SECONDS:
                odoo = Odoo(saved.login)
                self._open[system_id] = (time.monotonic(), saved.login, odoo)
            return odoo

    def adapter(self, system_id: str) -> OdooAdapter | None:
        odoo = self.odoo(system_id)
        try:
            own = holds(current(self.engine).program.doc, system_id)
        except NoRelease:
            return None
        declared = load_catalog().adapters["odoo"]["entities"]
        fields = lambda entity: declared.get(entity, {}).get("fields", {}) | {k: {"table": f["table"], "field": f["field"]} for k, f in own.get(entity, {}).items()}
        return odoo and OdooAdapter(odoo, fields, self.may_write(system_id), lambda user_id: self.person(system_id, user_id))

    def may_write(self, system_id: str) -> bool:
        with self.engine.connect() as c:
            return bool(c.execute(sa.text("SELECT 1 FROM registry.connection WHERE system_id = :s AND write_on_at IS NOT NULL"), {"s": system_id}).first())

    def person(self, system_id: str, user_id: str) -> str | None:
        with self.engine.connect() as c:
            return c.execute(sa.text("SELECT source_id FROM registry.source_user WHERE system_id = :s AND user_id = :u"), {"s": system_id, "u": user_id}).scalar()

    def allow_writing(self, system_id: str, by: str, on: bool) -> str | None:
        """Bật thì thử lại quyền ngay lúc đó. Trả câu giải thích khi không bật được."""
        if on:
            adapter = self.adapter(system_id)
            if adapter is None:
                return "Chưa có khóa để thử, hãy nhập khóa API"
            try:
                if "order" not in holds(current(self.engine).program.doc, system_id):
                    return "Bản này chỉ ghi được đơn bán, mà bản thiết kế không để đơn bán ở phần mềm này"
                if not adapter.can_write("order"):
                    return "Tài khoản Odoo này không có quyền ghi đơn bán"
            except (SourceRefused, SourceDown) as e:
                return str(e)
        with self.engine.begin() as c:
            c.execute(sa.text("UPDATE registry.connection SET write_on_at = CASE WHEN :o THEN now() END, write_on_by = CASE WHEN :o THEN :b END WHERE system_id = :s"),
                      {"o": on, "b": by, "s": system_id})
            trace.audit(c, by, "connection.write_on" if on else "connection.write_off", system_id=system_id)
        return None

    def check(self, system_id: str) -> dict:
        """Hỏi thử từng loại dữ liệu và ghi lại kết quả."""
        with self._lock:
            self._open.pop(system_id, None)
        adapter = self.adapter(system_id)
        if adapter is None:
            raise KeyError(system_id)
        wanted = list(holds(current(self.engine).program.doc, system_id))
        found: dict = {"version": None, "reason": None, "items": [], "can_write": False}
        try:
            found["version"] = adapter.odoo.version
            _ = adapter.odoo.context
            found["items"] = [asdict(f) for f in adapter.look_over(wanted)]
            readable = [f["entity"] for f in found["items"] if f["reason"] is None]
            found["can_write"] = any(adapter.can_write(e) for e in readable)
        except (SourceRefused, SourceDown) as e:
            found["reason"] = str(e)
        with self.engine.begin() as c:
            c.execute(sa.text("UPDATE registry.connection SET checked_at = now(), findings = CAST(:f AS jsonb) WHERE system_id = :s"),
                      {"f": json.dumps(found, ensure_ascii=False), "s": system_id})
        return found


async def recheck(connections: Connections) -> None:
    """Thử lại các kết nối mỗi giờ, kết nối đang hỏng thì mỗi 5 phút: khóa bị thu hồi lúc nửa đêm thì sáng ra đã biết."""
    while True:
        try:
            await asyncio.to_thread(recheck_due, connections)
        except Exception:
            log.exception("thử lại kết nối bị lỗi, lần sau làm lại")
        await asyncio.sleep(RECHECK_EVERY)


def recheck_due(connections: Connections) -> list[str]:
    with connections.engine.connect() as c:
        due = list(c.execute(sa.text("SELECT system_id FROM registry.connection WHERE checked_at < now() - CASE WHEN findings->>'reason' IS NULL "
                                     "THEN interval '1 hour' ELSE interval '5 minutes' END ORDER BY system_id")).scalars())
    done = []
    for system_id in due:
        try:
            connections.check(system_id)
            done.append(system_id)
        except (KeyError, NoRelease):  # khóa không mở được, hoặc chưa có bản thiết kế: trang Kết nối đã nói
            pass
    return done
