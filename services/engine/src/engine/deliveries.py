"""Hỏi Odoo xem đơn đang chờ đã giao xong chưa.

Odoo chỉ tự báo ra ngoài khi quản trị của khách dựng thêm tự động hóa, nên không trông vào đó. Mỗi vài phút đọc lại những
đơn đang có hồ sơ chờ. Báo trùng thì `receive_event` tự bỏ.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from datetime import UTC, datetime

import sqlalchemy as sa
from adapters import Adapter, SourceDown, SourceRefused

from . import people
from .desk import Desk
from .releases import NoRelease, current

EVENT = "inventory.delivered"
log = logging.getLogger(__name__)


async def look(engine: sa.Engine, desk: Desk, sources: Mapping[str, Adapter]) -> None:
    for system, module, order in await asyncio.to_thread(_delivered, engine, sources):
        await desk.receive_event(f"đọc:{system}:{order}", EVENT, module, {"order_id": order}, datetime.now(UTC))


def _delivered(engine: sa.Engine, sources: Mapping[str, Adapter]) -> list[tuple[str, str, str]]:
    try:
        doc = current(engine).program.doc
    except NoRelease:
        return []
    with engine.connect() as c:
        rows = c.execute(sa.text(f"SELECT DISTINCT e.module_instance_id AS module, e.match->>'order_id' AS order_id FROM runtime.event_wait e "
                                 f"JOIN runtime.workflow_run w ON w.id = e.run_id JOIN registry.app_user u ON u.id = w.requester "
                                 f"WHERE e.name = :n AND e.event_id IS NULL AND e.seen_at IS NULL AND w.ended_at IS NULL AND {people.WORLD} = 'real'"), {"n": EVENT}).all()
    waiting: dict[tuple[str, str], list[str]] = {}
    for module, order in rows:
        system = _where(doc, module)
        if order and system:
            waiting.setdefault((system, module), []).append(order)
    out = []
    for (system, module), orders in waiting.items():
        try:
            if system in sources:
                out += [(system, module, r["order_id"]) for r in sources[system].read("order", order_id=orders) if r.get("status") == "done"]
        except (SourceDown, SourceRefused) as e:
            log.warning("chưa hỏi được đơn đã giao ở %s: %s", system, e)
    return out


def _where(doc: dict, module: str) -> str | None:
    """Phần mềm giữ cả đơn lẫn kho của phân hệ này, và là Odoo. Kho nằm ở phần mềm khác thì đơn bên Odoo không nói được gì."""
    modules = doc["module_instances"]

    def system(entity: str) -> str | None:
        own = modules.get(module, {})
        holder = own if entity in own.get("data", {}) else next((m for m in modules.values() if m.get("data", {}).get(entity, {}).get("master")), None)
        return holder and holder["data"][entity].get("system_id", holder["system_id"])

    stock = system("stock")
    return stock if stock and stock == system("order") and doc["systems"][stock].get("connection", {}).get("platform") == "odoo" else None
