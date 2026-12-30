"""Nút trên màn hình: hiện nút nào, và bấm thì bắt đầu luồng nào.

Trình duyệt chỉ nói "nút này của màn hình này, các ô này". Luồng nào, tool nào thì tra ở bản đang chạy.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from adapters import Adapter, SourceDown
from core.compiler import Program
from core.refs import MissingValue, resolve
from core.rules import NoRule, ancestors, decide, pick_rule
from core.trial import all_steps
from core.worktime import LOCAL
from modules import ToolRefused

from . import config, forms, people, trace
from .errors import NotAllowed
from .gateway import Call, Caller, Denied, Gateway
from .releases import current
from .work import form_fields


def shown(program: Program, sources: Mapping[str, Adapter], user_id: str, held: list[tuple[str, str]], view_id: str, menu: set[str]) -> list[dict]:
    """Các nút người này dùng được. Nút gọi thẳng một tool và nút hỏi AI chưa có ở bản này nên không hiện."""
    out = []
    for key, m in program.doc["views"][view_id].get("methods", {}).items():
        run, mine = m["run"], [(r, u) for r, u in held if _sees(program, r, view_id) and key not in program.roles[r]["menu"][view_id].get("hide_methods", [])]
        if not mine:
            continue
        one = {"key": key, "label": m["label"], "block": m["on"].get("block"), "event": m["on"]["event"], "confirm": m.get("confirm"), "with": m.get("with", {})}
        if "open_view_id" in run and run["open_view_id"] in menu:
            out.append({**one, "kind": "open", "target": run["open_view_id"]})
        elif "export" in run:
            out.append({**one, "kind": "export", "target": run["export"]})
        elif "workflow_id" in run and (units := _units(program, mine, run["workflow_id"])):
            out.append({**one, "kind": "start", "target": None, "units": [{"id": u, "name": program.doc["org_units"][u]["name"]} for u in units],
                        "cannot": why_not(program, sources, run["workflow_id"], user_id), "fields": _fields(program, view_id, key, run["workflow_id"])})
    return out


def _sees(program: Program, role_id: str, view_id: str) -> bool:
    return view_id in program.roles[role_id].get("menu", {})


def _units(program: Program, mine: list[tuple[str, str]], workflow_id: str) -> list[str]:
    """Nơi người này bắt đầu được luồng. Giữ vai trò ở đơn vị trên thì lập cho đơn vị dưới bằng cách chọn; nơi mình đứng xếp trước."""
    may, units = people.starters(program, workflow_id), program.doc["org_units"]
    if "manual" not in program.workflows[workflow_id]["start"]:
        return []
    own = [u for r, u in mine if r in may]
    return list(dict.fromkeys([*own, *(x for x in units for u in own if u in ancestors(units, x))]))


def why_not(program: Program, sources: Mapping[str, Adapter], workflow_id: str, user_id: str) -> str | None:
    """Luồng ghi vào một phần mềm chưa ghi được thì nói ngay, đừng để hồ sơ chạy nửa chừng rồi kẹt."""
    modules, catalog = program.doc["module_instances"], program.catalog
    for step in all_steps(program.workflows, workflow_id):
        writes = step["type"] == "tool" and catalog.tools[step["tool"]].get("writes")
        if not writes:
            continue
        own = modules[step["module_instance_id"]]
        holder = own if writes["entity"] in own.get("data", {}) else next((m for m in modules.values() if m.get("data", {}).get(writes["entity"], {}).get("master")), None)
        system = holder["data"][writes["entity"]].get("system_id", holder["system_id"]) if holder else own["system_id"]
        why = sources[system].refuses_to_write(writes["entity"], user_id if step["as"] == "requester" else None) if system in sources else "Chưa có kết nối"
        if why:
            return f"Chưa ghi được vào “{program.doc['systems'][system]['name']}”, nên chưa gửi được. {why}. Tài khoản thử thì gửi được, trên số liệu mẫu."
    return None


def _fields(program: Program, view_id: str, method: str, workflow_id: str) -> list[dict]:
    form = next((b for b in program.doc["views"][view_id]["blocks"].values() if b["kind"] == "form" and b["show"].get("submit") == method), None)
    return form_fields(program.workflows[workflow_id]["start"]["manual"].get("input", {}), form["show"].get("inputs", {}) if form else {})


def workflow_of(engine: sa.Engine, user_id: str, view_id: str, method: str) -> str:
    """Luồng của nút này, nếu người này có nút đó."""
    program = current(engine).program
    m = program.doc.get("views", {}).get(view_id, {}).get("methods", {}).get(method)
    with engine.begin() as c:
        held = people._roles(c, user_id)
        if m and "workflow_id" in m["run"] and any(r in program.roles and _sees(program, r, view_id) and method not in program.roles[r]["menu"][view_id].get("hide_methods", []) for r, _ in held):
            return m["run"]["workflow_id"]
        trace.audit(c, user_id, "method.denied", view_id=view_id[:100], method=method[:100])
    raise NotAllowed("Bạn không có thao tác này")


def preview(engine: sa.Engine, sources: Mapping[str, Adapter], user_id: str, workflow_id: str, org_unit_id: str, data: dict) -> dict:
    """Tính trước giá trị và cho biết có phải chờ duyệt không, bằng đúng bước đầu và quy tắc của luồng. Không ghi gì, và
    không tính được thì trả trống: gửi thật vẫn xét lại từ đầu."""
    release = current(engine)
    program = release.program
    workflow, none = program.workflows[workflow_id], {"figures": [], "approval": None, "problem": None}
    if forms.problem(workflow["start"]["manual"].get("input", {}), data):
        return none
    seen: dict[str, Any] = {"start": data}
    try:
        key = workflow["first"]
        step = workflow["steps"][key]
        if step["type"] != "tool" or program.catalog.tools[step["tool"]]["risk"] != "read":
            return none
        gateway = Gateway(engine, sources)
        got = gateway.call(Call(step["tool"], step["module_instance_id"], resolve(step.get("with", {}), seen), "", Caller(user_id, org_unit_id))).data
        spec = program.catalog.tools[step["tool"]]["output"]
        money = next((k for k, o in spec.items() if o.get("type") == "money" and got.get(k) is not None), None)
        figures = [{"label": step.get("name", key), "type": "money", "value": got[money]}] if money else []
        seen[key] = got
        then = workflow["steps"].get(step.get("next")) if isinstance(step.get("next"), str) else None
        return {"figures": figures, "approval": _approval(engine, gateway, program, then, seen, org_unit_id) if then and then["type"] == "rule" else None, "problem": None}
    except ToolRefused as e:
        return {**none, "problem": str(e)}
    except (Denied, SourceDown, MissingValue, NoRule):
        return none


def _approval(engine: sa.Engine, gateway: Gateway, program: Program, step: dict, seen: dict, org_unit_id: str) -> str | None:
    rule = program.rules[pick_rule(program, step["rule_id"], org_unit_id=org_unit_id, on=datetime.now(LOCAL).date())]
    params, given = config.values(engine, program, org_unit_id=org_unit_id).params, resolve(step.get("with", {}), seen)
    facts, missing = gateway.facts(program, rule, given, params)
    if missing:
        return None
    levels = decide(rule, given, facts, params)["levels"]
    return ", rồi ".join(" hoặc ".join(people.label(program, a["role_id"]) for a in level) for level in levels) or None


# ---- ủy quyền duyệt


def delegations(engine: sa.Engine, user_id: str) -> dict:
    """Vai trò mình có thể ủy quyền, người nhận được, và những lần đang có hiệu lực hoặc sắp tới."""
    program = current(engine).program
    units = program.doc["org_units"]
    asked = _approving_roles(program)
    with engine.connect() as c:
        world = people.world_of(c, user_id)
        mine = [(r, u) for r, u in people._roles(c, user_id) if r in asked and u in units]
        others = c.execute(sa.text(f"SELECT u.id, u.name FROM registry.app_user u WHERE u.active AND u.id <> :u AND {people.WORLD} = :w ORDER BY u.name"),
                           {"u": user_id, "w": world}).mappings().all()
        rows = c.execute(sa.text("SELECT d.*, f.name AS from_name, t.name AS to_name FROM registry.delegation d JOIN registry.app_user f ON f.id = d.from_user "
                                 f"JOIN registry.app_user t ON t.id = d.to_user WHERE :u IN (d.from_user, d.to_user) AND d.ended_at IS NULL AND d.last_day >= {people.TODAY} "
                                 "ORDER BY d.first_day, d.id"), {"u": user_id}).mappings().all()
    name = lambda r, u: f"{people.label(program, r)}, {units.get(u, {}).get('name', u)}"
    return {"roles": [{"role_id": r, "org_unit_id": u, "name": name(r, u)} for r, u in mine], "people": [dict(p) for p in others],
            "current": [{"id": d["id"], "mine": d["from_user"] == user_id, "from_name": d["from_name"], "to_name": d["to_name"], "role": name(d["role_id"], d["org_unit_id"]),
                         "first_day": d["first_day"], "last_day": d["last_day"]} for d in rows]}


def _approving_roles(program: Program) -> set[str]:
    """Vai trò có thể phải duyệt gì đó, ở quy tắc hoặc ở bước duyệt của luồng."""
    found: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("levels", "approvers") and isinstance(v, list):
                    found.update(a["role_id"] for level in v for a in (level if isinstance(level, list) else [level]))
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk([program.rules, program.workflows])
    return found


def delegate(engine: sa.Engine, user_id: str, to_user: str, role_id: str, org_unit_id: str, first_day: date, last_day: date) -> None:
    today = datetime.now(LOCAL).date()
    if last_day < first_day or last_day < today:
        raise NotAllowed("Ngày cuối phải từ hôm nay trở đi và không trước ngày đầu")
    if (last_day - first_day).days > 366:
        raise NotAllowed("Mỗi lần ủy quyền không quá một năm")
    program = current(engine).program
    with engine.begin() as c:
        if role_id not in _approving_roles(program) or (role_id, org_unit_id) not in people._roles(c, user_id):
            raise NotAllowed("Bạn chỉ ủy quyền được vai trò duyệt mà chính bạn đang giữ")
        other = c.execute(sa.text("SELECT 1 FROM registry.app_user WHERE id = :u AND active"), {"u": to_user}).first()
        if to_user == user_id or other is None or people.world_of(c, to_user) != people.world_of(c, user_id):
            raise NotAllowed("Không ủy quyền được cho người này")
        c.execute(sa.text("INSERT INTO registry.delegation (from_user, to_user, role_id, org_unit_id, first_day, last_day) VALUES (:f, :t, :r, :o, :a, :b)"),
                  {"f": user_id, "t": to_user, "r": role_id, "o": org_unit_id, "a": first_day, "b": last_day})
        trace.audit(c, user_id, "delegation.made", to=to_user, role_id=role_id, org_unit_id=org_unit_id, first_day=first_day, last_day=last_day)


def end_delegation(engine: sa.Engine, user_id: str, delegation_id: int) -> None:
    with engine.begin() as c:
        if not c.execute(sa.text("UPDATE registry.delegation SET ended_at = now() WHERE id = :i AND from_user = :u AND ended_at IS NULL RETURNING id"),
                         {"i": delegation_id, "u": user_id}).first():
            raise NotAllowed("Không tìm thấy lần ủy quyền này")
        trace.audit(c, user_id, "delegation.ended", id=delegation_id)
