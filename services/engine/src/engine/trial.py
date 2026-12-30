"""Chạy thử một luồng ngay trên bản chạy, trước khi doanh nghiệp có người dùng và phần mềm nguồn thật.

Mỗi vai trò có một người thử ở mỗi đơn vị; khách và mặt hàng là dữ liệu thử. Mọi việc giao cho người đều được bấm hộ,
qua đúng cửa mà màn hình thật sẽ dùng.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import sqlalchemy as sa
from adapters.fake import FakeAdapter
from core.compiler import Program
from core.rules import ancestors
from core.trial import all_steps, trial_flows

from . import people
from .desk import Desk, NotAllowed
from .explain import TraceLine
from .releases import current

NAMED = "Người thử: "
SAID = "Đồng ý, chạy thử"
CLOSING = 5.0  # giây chờ hồ sơ đóng hẳn sau khi hủy

#: Dữ liệu thử theo loại, nạp vào phần mềm nào giữ loại đó. Đủ cho rất nhiều đơn: mỗi lần chạy thử giữ thêm hàng.
SAMPLES: dict[str, list[dict]] = {
    "product": [{"product_id": f"THU-{i}", "product_code": f"THU-{i}", "product_name": f"Hàng thử {i}", "price": 10_000_000,
                 "floor_price": 7_000_000} for i in (1, 2)],
    "stock": [{"product_id": f"THU-{i}", "warehouse_id": "KHO-THU", "on_hand": 1_000_000} for i in (1, 2)],
    "customer": [{"customer_id": "KHACH-THU", "name": "Khách thử"}],
    "receivable": [{"customer_id": "KHACH-THU", "amount": 0, "credit_limit": 1_000_000_000_000}],
}
ITEMS = [{"product_id": "THU-1", "quantity": 2}, {"product_id": "THU-2", "quantity": 1}]
IDS = {"customer_id": "KHACH-THU", "product_id": "THU-1"}
BLANKS: dict[str, Any] = {"string": "Chạy thử", "list": ITEMS, "object": {}, "money": 1_000_000, "number": 1, "percent": 0, "boolean": True}


@dataclass(frozen=True)
class TrialResult:
    status: str  # done, stopped, cancelled
    lines: list[TraceLine]


async def run(engine: sa.Engine, desk: Desk, sources: Mapping[str, FakeAdapter], workflow_id: str, values: dict,
              limit: float = 40, request_id: str | None = None, customer_id: str | None = None) -> TrialResult:
    """Chạy tới khi xong. Kẹt, hoặc quá `limit` giây, thì hủy hồ sơ. `request_id` trùng thì trả lại hồ sơ cũ.
    `customer_id`: thử với một khách có trong file đã nạp, trống thì dùng khách thử."""
    user_id, unit, data = await asyncio.to_thread(_prepare, engine, sources, workflow_id, values, customer_id or IDS["customer_id"])
    run_id = await desk.start(workflow_id, user_id, unit, data, request_id or str(uuid.uuid4()))
    give_up, dropped = time.monotonic() + limit, False
    while (status := await asyncio.to_thread(_status, engine, run_id)) is None:
        late = time.monotonic() >= give_up
        if dropped and late:
            break
        if not dropped:
            with suppress(NotAllowed):  # hồ sơ vừa đổi trạng thái giữa lúc đọc và lúc bấm: vòng sau đọc lại
                if why := f"Chưa xong sau {limit:g} giây" if late else await press(engine, desk, run_id):
                    await desk.abandon(run_id, why)
                    give_up, dropped = time.monotonic() + CLOSING, True
        await asyncio.sleep(0.2)
    return TrialResult(status or "cancelled", await desk.explain(run_id))


async def press(engine: sa.Engine, desk: Desk, run_id: str) -> str | None:
    """Bấm hộ mọi việc hồ sơ đang chờ: duyệt, làm việc được giao, báo sự kiện. Trả lý do khi không ai bấm được."""
    todo, stuck = await asyncio.to_thread(_waiting, engine, run_id)
    if stuck:
        return stuck
    for kind, row_id, *about in todo:
        if kind == "approval":
            await desk.decide(row_id, about[0], "approved", SAID)
        elif kind == "task":
            await desk.complete_task(row_id, *about)
        else:
            await desk.receive_event(str(uuid.uuid4()), *about, datetime.now(UTC))
    return None


def _status(engine: sa.Engine, run_id: str) -> str | None:
    with engine.connect() as c:
        return c.execute(sa.text("SELECT CASE WHEN ended_at IS NOT NULL THEN status END FROM runtime.workflow_run WHERE id = :r"), {"r": run_id}).scalar_one()


def _waiting(engine: sa.Engine, run_id: str) -> tuple[list[tuple], str | None]:
    program, todo = current(engine).program, []
    with engine.connect() as c:
        def rows(sql: str) -> list[sa.RowMapping]:
            return list(c.execute(sa.text(sql), {"r": run_id}).mappings())

        run = rows("SELECT * FROM runtime.workflow_run WHERE id = :r")[0]
        for a in rows("SELECT * FROM runtime.approval WHERE run_id = :r AND status = 'open'"):
            level = a["levels"][a["level"]]
            who = people.eligible(c, program, level, run["org_unit_id"], people.asking(c, run_id) | {a["requested_by"]})
            if not who:
                return [], people.nobody(program, [level])
            todo.append(("approval", str(a["id"]), who[0]))
        for t in rows("SELECT * FROM runtime.task WHERE run_id = :r AND status = 'open' AND kind <> 'undo'"):
            if t["kind"] == "stuck":
                return [], "Hồ sơ bị kẹt"
            who = people.holders(c, program, t["role_id"], t["at"], t["org_unit_id"], trial=True)
            if not who:
                return [], f"Không có ai giữ vai trò {people.label(program, t['role_id'])} để làm việc được giao"
            todo.append(("task", str(t["id"]), who[0], _answers(t["fields"], run["input"])))
        for w in rows("SELECT * FROM runtime.event_wait WHERE run_id = :r AND event_id IS NULL AND seen_at IS NULL"):
            todo.append(("event", str(w["id"]), w["name"], w["module_instance_id"], w["match"]))
    return todo, None


def _answers(fields: dict, start: dict) -> dict:
    """Điền việc được giao bằng số người chạy thử vừa nhập: cùng tên ô, không có thì cùng loại số."""
    numbers = [v for v in start.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    out = {}
    for name, spec in fields.items():
        same_kind = numbers[:1] if spec["type"] in ("money", "number") else []
        out[name] = start[name] if name in start else (same_kind or [_blank(name, spec["type"])])[0]
    return out


def _blank(name: str, type_: str) -> Any:
    if type_ == "date":
        return date.today().isoformat()
    return IDS.get(name, BLANKS["string"]) if type_ == "string" else BLANKS[type_]


# ---- chuẩn bị: người, hàng, ai bắt đầu


def _prepare(engine: sa.Engine, sources: Mapping[str, FakeAdapter], workflow_id: str, values: dict, customer_id: str) -> tuple[str, str, dict]:
    program = current(engine).program
    flow = next((f for f in trial_flows(program.doc) if f.workflow_id == workflow_id), None)
    if flow is None:
        raise NotAllowed("Luồng này không chạy thử được ở bản phát hành đang chạy")
    with engine.begin() as c:
        c.execute(sa.text("SELECT pg_advisory_xact_lock(hashtextextended('trial', 0))"))  # hai lần bấm cùng lúc chỉ nạp một lần
        if c.execute(sa.text("SELECT 1 FROM registry.app_user WHERE NOT trial LIMIT 1")).first():
            raise NotAllowed("Doanh nghiệp đã có người dùng thật nên không chạy thử ở đây nữa")
        _hire(c, program)
        _stock_up(program, sources, customer_id)
        user_id, unit = _starter(c, program, workflow_id)
    asked, inputs = {f.name for f in flow.fields}, program.workflows[workflow_id]["start"]["manual"].get("input") or {}
    feeds = _feeds(program, workflow_id)
    ids = {**IDS, "customer_id": customer_id}
    filled = {name: ids.get(feeds.get(name, name)) if spec["type"] == "string" and feeds.get(name, name) in ids else _blank(name, spec["type"]) for name, spec in inputs.items() if name not in asked}
    return user_id, unit, {**filled, **values}


def _hire(c: sa.Connection, program: Program) -> None:
    found = [{"u": f"thu:{role_id}:{unit}", "n": NAMED + role["label"], "r": role_id, "o": unit}
             for role_id, role in program.roles.items() for unit in program.doc["org_units"]]
    if found:
        c.execute(sa.text("INSERT INTO registry.app_user (id, name, trial) VALUES (:u, :n, true) ON CONFLICT (id) DO UPDATE SET name = excluded.name"), found)
        c.execute(sa.text("INSERT INTO registry.user_role (user_id, role_id, org_unit_id) VALUES (:u, :r, :o) ON CONFLICT DO NOTHING"), found)


def _stock_up(program: Program, sources: Mapping[str, FakeAdapter], customer_id: str) -> None:
    """Nạp hàng thử vào nguồn giả. Dữ liệu lấy từ file thì để nguyên file người dùng đã nạp."""
    held = {(d.get("system_id", m["system_id"]), entity) for m in program.doc["module_instances"].values()
            for entity, d in m.get("data", {}).items() if entity in SAMPLES}
    for system_id, entity in sorted(held):
        key = next(iter(SAMPLES[entity][0]))
        if not hasattr(sources[system_id], "seed"):
            continue
        there = {r.get(key) for r in sources[system_id].read(entity)}
        rows = [{**r, "customer_id": customer_id} if "customer_id" in r else r for r in SAMPLES[entity]]
        sources[system_id].seed(entity, [r for r in rows if r[key] not in there])


def _starter(c: sa.Connection, program: Program, workflow_id: str) -> tuple[str, str]:
    """Người thử đầu tiên bắt đầu được luồng và có quyền với mọi tool luồng gọi dưới tên họ. Ưu tiên đơn vị nhỏ nhất, vì
    người duyệt được tìm từ đó ngược lên; chủ doanh nghiệp xét sau cùng."""
    units, owner = program.doc["org_units"], program.doc["business"].get("approval_policy", {}).get("owner_role_id")
    order = sorted(((role, unit) for unit in units for role in program.roles),
                   key=lambda x: (-len(list(ancestors(units, x[1]))), x[0] == owner))
    tools = [(s["tool"], s["module_instance_id"]) for s in all_steps(program.workflows, workflow_id)
             if s["type"] == "tool" and s["as"] == "requester"]
    may = people.starters(program, workflow_id)
    for role, unit in order:
        user_id = f"thu:{role}:{unit}"
        if role in may and people.may_start(c, program, user_id, workflow_id, unit) and all(
                (people.may_read if program.catalog.tools[tool]["risk"] == "read" else people.may_write)(c, program, user_id, tool, at)
                for tool, at in tools):
            return user_id, unit
    raise NotAllowed("Chưa vai trò nào vừa được bắt đầu luồng này vừa có quyền với các tool nó gọi. Hãy xem lại phần vai trò trong bản thiết kế")


def _feeds(program: Program, workflow_id: str) -> dict[str, str]:
    """Ô bắt đầu → tên tham số nó đổ vào, để ô `khach` đưa vào `customer_id` cũng được điền đúng mã khách thử."""
    return {given.removeprefix("$start."): name for step in program.workflows[workflow_id]["steps"].values()
            for name, given in step.get("with", {}).items()
            if name in IDS and isinstance(given, str) and given.startswith("$start.")}
