"""Màn hình của từng người: menu nào, khối nào, được thấy dòng của ai. Chỉ đọc.

Trình duyệt chỉ nói "khối này của màn hình này, bộ lọc này". Tool nào được gọi, lọc theo ai đều tra ở bản phát hành và
CSDL, nên sửa yêu cầu gửi lên cũng không thấy thêm được gì.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import sqlalchemy as sa
from adapters import Adapter
from core.catalog import load_catalog
from core.compiler import Program
from core.refs import resolve
from core.rules import ancestors
from core.worktime import LOCAL
from modules import ToolRefused

from . import actions, config, trace
from .gateway import Call, Caller, Gateway, Scope
from .releases import current

MAX_ROWS, MAX_DAYS, MAX_TEXT = 500, 400, 200
READY = ("metric", "table", "chart", "calendar")  # các loại khối trang đã vẽ được
WIDTH = {"own": 0, "assigned": 1, "unit": 1, "branch": 2, "company": 3, "group": 4}


class NoSuchView(Exception):
    """Không có trong menu của người này. Không nói màn hình có tồn tại hay không."""


class BadFilter(Exception):
    pass


@dataclass(frozen=True)
class Viewer:
    user_id: str
    trial: bool


@dataclass(frozen=True)
class BlockData:
    rows: list[dict]
    more: bool  # còn dòng chưa trả về
    as_of: datetime
    sources: list[str]
    notes: list[str]  # những gì khiến số liệu này chưa đủ


def owned_systems(doc: dict) -> list[str]:
    """Phần mềm giữ loại dữ liệu có người đứng tên trên từng dòng."""
    entities = load_catalog().entities
    return sorted({d.get("system_id", m["system_id"]) for m in doc["module_instances"].values()
                   for e, d in m.get("data", {}).items() if "owner" in entities.get(e, {})}, key=lambda s: doc["systems"][s]["no"])


def _held(c: sa.Connection, program: Program, user_id: str) -> list[tuple[str, str]]:
    """Các cặp (vai trò, đơn vị) người này đang giữ và bản đang chạy còn dùng."""
    rows = c.execute(sa.text("SELECT r.role_id, r.org_unit_id FROM registry.user_role r JOIN registry.app_user u ON u.id = r.user_id "
                             "WHERE u.id = :u AND u.active ORDER BY 1, 2"), {"u": user_id})
    return [(r, o) for r, o in rows if program.roles.get(r, {}).get("enabled", False) and o in program.doc["org_units"]]


def menu(engine: sa.Engine, viewer: Viewer, adapters: Mapping[str, Adapter] | None = None) -> dict:
    """Menu, trang chủ và cách vẽ từng màn hình, gộp từ mọi vai trò của người này."""
    program = current(engine).program
    doc, items, home, roles = program.doc, {}, {}, []
    with engine.connect() as c:
        held = _held(c, program, viewer.user_id)
    for role_id in dict.fromkeys(r for r, _ in held):
        role = program.roles[role_id]
        roles.append(role["label"])
        for view_id, m in role.get("menu", {}).items():
            if view_id in doc.get("views", {}):
                items.setdefault(view_id, {"view_id": view_id, "group": m.get("group"), "order": m["order"]})
        for card in role.get("home", {}).values():
            if card["block"] in doc.get("views", {}).get(card["view_id"], {}).get("blocks", {}):
                home.setdefault((card["view_id"], card["block"]), card)
    views = {v: _shown(doc["views"][v], actions.shown(program, {} if adapters is None else adapters, viewer.user_id, held, v, set(items))) for v in {*items, *(v for v, _ in home)}}
    asked = any(f["type"] == "org_unit" for v in views.values() for f in v["filters"])
    return {"org_units": {u: x["name"] for u, x in doc["org_units"].items()} if asked else {}, "roles": roles, "menu": sorted(items.values(), key=lambda i: i["order"]), "views": views,
            "home": [{"view_id": v, "block": b, "size": x.get("size", "half")} for (v, b), x in sorted(home.items(), key=lambda i: i[1]["order"])]}


def _shown(view: dict, methods: list[dict]) -> dict:
    """Phần trang cần để vẽ. Không gửi tên tool, tên luồng hay nút chưa dùng được."""
    starts = {m["key"] for m in methods if m["kind"] == "start"}
    blocks = [{"key": k, "kind": b["kind"], "title": b.get("title"), "size": b.get("size", "full"), "show": b["show"], "ready": b["kind"] in READY or b["kind"] == "form" and b["show"].get("submit") in starts}
              for k, b in sorted(view["blocks"].items(), key=lambda i: i[1]["order"])]
    return {"label": view["label"], "blocks": blocks, "methods": methods,
            "filters": [{"key": k, "label": f["label"], "type": f["type"], "options": f.get("options"), "value": _start(f)} for k, f in view.get("filters", {}).items()]}


# ---- bộ lọc


def _today() -> date:
    return datetime.now(LOCAL).date()


def _month(d: date, months: int = 0) -> date:
    n = d.year * 12 + d.month - 1 + months
    return date(n // 12, n % 12 + 1, 1)


def period(name: str, today: date) -> list[str] | None:
    """Kỳ đặt tên sẵn, tính cả hai đầu. Tuần bắt đầu từ thứ Hai."""
    monday, quarter = today - timedelta(days=today.weekday()), _month(today, -((today.month - 1) % 3))
    day = timedelta(days=1)
    found = {
        "today": (today, today), "yesterday": (today - day, today - day),
        "this_week": (monday, monday + 6 * day), "last_week": (monday - 7 * day, monday - day), "next_week": (monday + 7 * day, monday + 13 * day),
        "this_month": (_month(today), _month(today, 1) - day), "last_month": (_month(today, -1), _month(today) - day),
        "this_quarter": (quarter, _month(quarter, 3) - day), "last_quarter": (_month(quarter, -3), quarter - day),
        "this_year": (date(today.year, 1, 1), date(today.year, 12, 31)),
    }.get(name)
    return [d.isoformat() for d in found] if found else None


def _start(f: dict) -> Any:
    """Giá trị lúc mở màn hình."""
    given, kind = f.get("default"), f["type"]
    if kind == "date_range":
        return period(str(given), _today()) or period("this_month", _today())
    if kind == "date":
        return _today().isoformat() if given in (None, "today") else given
    if kind == "month":
        return _month(_today()).isoformat() if given in (None, "this_month") else given
    return given


def _day(v: Any) -> date:
    try:
        return date.fromisoformat(v)
    except (TypeError, ValueError):
        raise BadFilter("Ngày không hợp lệ") from None


def _clean(f: dict, v: Any, units: Iterable[str]) -> Any:
    if v in (None, "", []):
        return _start(f) if f["type"] == "date_range" else None
    kind, label = f["type"], f["label"]
    if kind == "date_range":
        if not isinstance(v, list) or len(v) != 2:
            raise BadFilter(f"{label}: cần ngày đầu và ngày cuối")
        a, b = _day(v[0]), _day(v[1])
        if not 0 <= (b - a).days <= MAX_DAYS:
            raise BadFilter(f"{label}: ngày cuối phải sau ngày đầu, và cả kỳ không quá {MAX_DAYS} ngày")
        return [a.isoformat(), b.isoformat()]
    if kind in ("date", "month"):
        return _day(v).isoformat()
    if not isinstance(v, str) or len(v) > MAX_TEXT:
        raise BadFilter(f"{label}: chữ quá dài")
    if kind == "choice" and v not in f.get("options", []) or kind == "org_unit" and v not in units:
        raise BadFilter(f"{label}: không có lựa chọn này")
    return v.strip()


# ---- số liệu của một khối


def read_block(engine: sa.Engine, adapters: Mapping[str, Adapter], viewer: Viewer, view_id: str, block_key: str, given: dict) -> BlockData:
    """Raise NoSuchView, BadFilter, Denied, ToolRefused, SourceDown."""
    program = current(engine).program
    doc = program.doc
    with engine.begin() as c:
        held = [(r, o) for r, o in _held(c, program, viewer.user_id)
                if view_id in program.roles[r].get("menu", {}) or any((x["view_id"], x["block"]) == (view_id, block_key) for x in program.roles[r].get("home", {}).values())]
        view = doc.get("views", {}).get(view_id)
        block = view["blocks"].get(block_key) if view else None
        if not held or block is None or "source" not in block:
            trace.audit(c, viewer.user_id, "view.denied", view_id=view_id[:100], block=block_key[:100])
            view = None
        else:
            scope = _scope(c, program, viewer, held)
    if view is None:
        raise NoSuchView("Bạn không có màn hình này")
    filters = {k: _clean(f, given.get(k), doc["org_units"]) for k, f in view.get("filters", {}).items()}
    source = block["source"]
    params = config.values(engine, program, org_unit_id=held[0][1]).params if _asks_params(source) else {}
    args = resolve(source.get("with", {}), {"filters": filters, "params": params})
    call = Call(source["tool"], source.get("module_instance_id", view["module_instance_id"]), args, "", Caller(viewer.user_id, held[0][1]))
    data, used, refused = Gateway(engine, adapters).look(call, scope)
    rows = data if isinstance(data, list) else [data]
    stamps = [t for system, entity in used if (t := getattr(adapters[system], "loaded_at", lambda _: None)(entity))]
    return BlockData(rows[:MAX_ROWS], len(rows) > MAX_ROWS, min(stamps, default=datetime.now(UTC)),
                     [doc["systems"][s]["name"] for s in dict.fromkeys(s for s, _ in used)], list(dict.fromkeys(refused + _notes(program, adapters, scope, used))))


def _notes(program: Program, adapters: Mapping[str, Adapter], scope: Scope, used: list[tuple[str, str]]) -> list[str]:
    out = []
    for system, entity in used:
        what, where = program.catalog.entities[entity], program.doc["systems"][system]["name"]
        if (loaded := getattr(adapters[system], "loaded_at", None)) and loaded(entity) is None:
            out.append(f"Chưa nạp file {what['label']} lần nào")
        elif "owner" in what and scope.owners is not None and (n := scope.unknown.get(system)):
            out.append(f"Chưa tính {n} người trong phạm vi của bạn, vì chưa biết mã nhân viên của họ ở phần mềm “{where}”")
    return out


def _asks_params(source: dict) -> bool:
    return any(isinstance(v, str) and v.startswith("$params.") for v in source.get("with", {}).values())


def _scope(c: sa.Connection, program: Program, viewer: Viewer, held: list[tuple[str, str]]) -> Scope:
    """Gộp phạm vi của mọi vai trò mở được màn hình này."""
    units = program.doc["org_units"]
    owners: set[str] = set()
    for role_id, unit in held:
        width = WIDTH[program.roles[role_id]["scope"]]
        if width == WIDTH["group"]:
            return Scope(None)
        if width == WIDTH["own"]:
            owners.add(viewer.user_id)
            continue
        kinds = {WIDTH["branch"]: ("branch", "company"), WIDTH["company"]: ("company",)}.get(width)
        top = unit if kinds is None else next((u for u in ancestors(units, unit) if units[u]["kind"] in kinds), unit)
        if units[top]["parent_id"] is None:  # cả cây là cả doanh nghiệp, tính luôn dòng không ghi ai đứng tên
            return Scope(None)
        inside = [u for u in units if top in ancestors(units, u)]
        owners |= set(c.execute(sa.text("SELECT r.user_id FROM registry.user_role r JOIN registry.app_user u ON u.id = r.user_id "
                                        "WHERE u.trial = :t AND r.org_unit_id = ANY(:o)"), {"t": viewer.trial, "o": inside}).scalars())
        owners.add(viewer.user_id)
    codes: dict[str, set[str]] = {}
    if viewer.trial:  # dữ liệu mẫu dùng luôn mã người dùng làm mã ở nguồn
        codes = {s: owners for s in program.doc["systems"]}
    else:
        for r in c.execute(sa.text("SELECT system_id, source_id FROM registry.source_user WHERE user_id = ANY(:u)"), {"u": sorted(owners)}):
            codes.setdefault(r.system_id, set()).add(r.source_id)
    return Scope(frozenset(owners), {s: frozenset(x) for s, x in codes.items()}, {} if viewer.trial else _unlinked(c, program, owners))


def _unlinked(c: sa.Connection, program: Program, owners: set[str]) -> dict[str, int]:
    """Hệ thống → số người đang làm mà chưa biết mã ở đó. Người không giữ vai trò bán hàng cũng bị đếm; nói thừa còn hơn thiếu."""
    return {s: c.execute(sa.text("SELECT count(*) FROM registry.app_user u WHERE u.id = ANY(:u) AND u.active AND NOT EXISTS "
                                 "(SELECT 1 FROM registry.source_user x WHERE x.user_id = u.id AND x.system_id = :s)"), {"u": sorted(owners), "s": s}).scalar_one()
            for s in owned_systems(program.doc)}
