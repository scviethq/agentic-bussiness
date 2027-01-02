"""Những gì một người thấy ở "Việc của tôi", "Hộp duyệt" và trang hồ sơ. Chỉ đọc; bấm thì đi qua `Desk`.

Mã khách, mã hàng được đổi ra tên ngay ở đây, để trang không phải biết phần mềm nguồn.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from adapters import Adapter, SourceDown, SourceRefused
from core.compiler import Program

from . import people
from .errors import NotAllowed
from .explain import explain
from .releases import at, current

Sources = Callable[[str], Mapping[str, Adapter]]  # người → nguồn của người đó
RECENT = 50
MAX_ROWS = 500
#: Ô chứa mã của một danh mục: loại dữ liệu và trường hiện ra cho người đọc.
PICKS = {"customer_id": ("customer", "name", None), "product_id": ("product", "product_name", "product_code")}
LINE = "product_id"  # ô kiểu danh sách là các dòng hàng {product_id, quantity}


@dataclass(frozen=True)
class Shown:
    label: str
    type: str
    value: Any  # với danh sách: [{name, quantity}]


def held_roles(c: sa.Connection, user_id: str) -> set[str]:
    """Vai trò đang giữ, và vai trò được ủy quyền duyệt hôm nay."""
    return {r for r, _ in people._roles(c, user_id)} | {d["role_id"] for d in people.lent_to(c, user_id)}


# ---- ai được thấy gì


def _tasks(c: sa.Connection, program: Program, user_id: str) -> list[sa.RowMapping]:
    roles = held_roles(c, user_id)
    rows = c.execute(sa.text("SELECT t.*, w.workflow_id, w.release_seq, w.requester, w.org_unit_id AS run_unit, w.input FROM runtime.task t "
                             "JOIN runtime.workflow_run w ON w.id = t.run_id WHERE t.status = 'open' AND (w.ended_at IS NULL OR t.kind = 'undo') ORDER BY t.created_at")).mappings().all()
    world = people.world_of(c, user_id)
    return [t for t in rows if t["role_id"] in roles and people.world_of_run(c, t["run_id"]) == world and (
        people.is_owner(c, program, user_id, t["run_unit"]) if t["kind"] == "stuck" else people.holds(c, program, user_id, t["role_id"], t["at"], t["org_unit_id"], world))]


def _approvals(c: sa.Connection, program: Program, user_id: str) -> list[sa.RowMapping]:
    roles = held_roles(c, user_id)
    rows = c.execute(sa.text("SELECT a.*, w.workflow_id, w.release_seq, w.requester, w.org_unit_id AS run_unit, w.input FROM runtime.approval a "
                             "JOIN runtime.workflow_run w ON w.id = a.run_id WHERE a.status = 'open' AND a.due_at > now() AND w.ended_at IS NULL ORDER BY a.created_at")).mappings().all()
    return [a for a in rows if roles & {x["role_id"] for x in a["levels"][a["level"]]}
            and user_id in people.eligible(c, program, a["levels"][a["level"]], a["run_unit"], people.asking(c, a["run_id"]) | {a["requested_by"]})]


def may_see(c: sa.Connection, program: Program, user_id: str, run: sa.RowMapping) -> bool:
    """Người lập, người đang phải xử lý, người đã xử lý, và chủ doanh nghiệp."""
    if people.world_of(c, user_id) != people.world_of_run(c, run["id"]):
        return False
    if run["requester"] == user_id or people.is_owner(c, program, user_id, run["org_unit_id"]):
        return True
    if c.execute(sa.text("SELECT 1 FROM runtime.task WHERE run_id = :r AND done_by = :u UNION ALL "
                         "SELECT 1 FROM runtime.approval WHERE run_id = :r AND decisions @> CAST(:d AS jsonb) UNION ALL "
                         "SELECT 1 FROM runtime.notice WHERE run_id = :r AND to_user = :u LIMIT 1"),
                 {"r": run["id"], "u": user_id, "d": f'[{{"by": {_quoted(user_id)}}}]'}).first():
        return True
    return any(x["run_id"] == run["id"] for x in (*_tasks(c, program, user_id), *_approvals(c, program, user_id)))


def _quoted(text: str) -> str:
    import json

    return json.dumps(text)


# ---- danh sách


def counts(engine: sa.Engine, user_id: str) -> dict[str, int]:
    program = current(engine).program
    with engine.connect() as c:
        unread = c.execute(sa.text("SELECT count(*) FROM runtime.notice WHERE to_user = :u AND read_at IS NULL"), {"u": user_id}).scalar_one()
        return {"tasks": len(_tasks(c, program, user_id)), "approvals": len(_approvals(c, program, user_id)), "notices": unread}


def inbox(engine: sa.Engine, sources: Mapping[str, Adapter], user_id: str) -> dict:
    program = current(engine).program
    with engine.connect() as c:
        names = _names(c)
        tasks, approvals = _tasks(c, program, user_id), _approvals(c, program, user_id)
        mine = c.execute(sa.text("SELECT * FROM runtime.workflow_run WHERE requester = :u ORDER BY started_at DESC LIMIT :n"), {"u": user_id, "n": RECENT}).mappings().all()
        notices = c.execute(sa.text("SELECT id, run_id, text, created_at, read_at FROM runtime.notice WHERE to_user = :u ORDER BY created_at DESC LIMIT :n"),
                            {"u": user_id, "n": RECENT}).mappings().all()
        waiting = {str(r["id"]): _waiting_for(c, program, r) for r in mine if r["ended_at"] is None}
    book = Book(program, sources, [t["input"] for t in (*tasks, *approvals, *mine)])
    title = lambda r: _title(engine, program, r)
    return {
        "tasks": [{"id": str(t["id"]), "run_id": str(t["run_id"]), "kind": t["kind"], "title": title(t), "step": _step_name(engine, t), "requester": names.get(t["requester"], ""),
                   "note": t["note"], "due_at": t["due_at"], "created_at": t["created_at"], "input": book.show(_inputs(engine, t), t["input"])} for t in tasks],
        "approvals": [{"id": str(a["id"]), "run_id": str(a["run_id"]), "title": title(a), "requester": names.get(a["requester"], ""), "due_at": a["due_at"],
                       "created_at": a["created_at"], "input": book.show(_inputs(engine, a), a["input"])} for a in approvals],
        "mine": [{"id": str(r["id"]), "title": title(r), "status": r["status"], "started_at": r["started_at"], "ended_at": r["ended_at"],
                  "waiting": waiting.get(str(r["id"])), "input": book.show(_inputs(engine, r), r["input"])} for r in mine],
        "notices": [{**n, "id": str(n["id"]), "run_id": str(n["run_id"])} for n in notices],
    }


def read_notices(engine: sa.Engine, user_id: str) -> None:
    with engine.begin() as c:
        c.execute(sa.text("UPDATE runtime.notice SET read_at = now() WHERE to_user = :u AND read_at IS NULL"), {"u": user_id})


# ---- một hồ sơ


def run_page(engine: sa.Engine, sources: Mapping[str, Adapter], user_id: str, run_id: str) -> dict | None:
    """None là không có hồ sơ này, hoặc không được xem: hai trường hợp nói giống nhau."""
    program = current(engine).program
    with engine.connect() as c:
        run = c.execute(sa.text("SELECT * FROM runtime.workflow_run WHERE id = :r"), {"r": run_id}).mappings().first()
        if run is None or not may_see(c, program, user_id, run):
            return None
        tasks = [t for t in _tasks(c, program, user_id) if t["run_id"] == run["id"]]
        approvals = [a for a in _approvals(c, program, user_id) if a["run_id"] == run["id"]]
        names, world, owner = _names(c), people.world_of_run(c, run_id), people.is_owner(c, program, user_id, run["org_unit_id"])
        waiting = _waiting_for(c, program, run) if run["ended_at"] is None else None
        waits = c.execute(sa.text("SELECT 1 FROM runtime.event_wait WHERE run_id = :r AND event_id IS NULL AND seen_at IS NULL"), {"r": run_id}).first()
        ruled = c.execute(sa.text("SELECT step, data FROM runtime.trace_step WHERE run_id = :r AND kind = 'rule' ORDER BY id DESC LIMIT 1"), {"r": run_id}).mappings().first()
        read = {r["step"]: r["data"] for r in c.execute(sa.text("SELECT step, data FROM runtime.trace_step WHERE run_id = :r AND kind = 'tool' ORDER BY id"), {"r": run_id}).mappings()} if tasks else {}
        unclear = c.execute(sa.text("SELECT 1 FROM runtime.tool_call WHERE run_id = :r AND status IN ('unknown', 'started') LIMIT 1"), {"r": run_id}).first()
    workflow = at(engine, run["release_seq"]).program.workflows[run["workflow_id"]]
    lines = explain(engine, run_id)
    book = Book(program, sources, [run["input"], *(a["command"]["args"] for a in approvals if a["command"])])
    given = _review_values(workflow, tasks, run, lines)
    return {
        "id": str(run["id"]), "title": workflow["name"], "status": run["status"], "reason": run["reason"], "requester": names.get(run["requester"], ""),
        "org_unit": program.doc["org_units"].get(run["org_unit_id"], {}).get("name", ""), "started_at": run["started_at"], "ended_at": run["ended_at"], "waiting": waiting,
        "input": book.show(_inputs(engine, run), run["input"]),
        "lines": [{"at": x.at, "step": x.step, "text": _plain(program, x)} for x in lines],
        "approvals": [_ask(program, workflow, _inputs(engine, run), book, a, ruled) for a in approvals],
        "tasks": [{"id": str(t["id"]), "kind": t["kind"], "step": _step_name(engine, t), "note": t["note"], "due_at": t["due_at"],
                   "fields": [] if t["kind"] == "stuck" else form_fields(t["fields"], _form_of(program, workflow, t["step"])), "values": given.get(str(t["id"]), {}),
                   **(_to_review(engine, run, t, read) if t["kind"] == "human" else {"blocks": [], "notes": []}),
                   "needs": _need_fields(engine, program, run, t) if t["kind"] == "stuck" else [], "can_skip": t["kind"] == "stuck" and t["fields"].get("needs") is not None,
                   "unclear": t["kind"] == "stuck" and bool(unclear)} for t in tasks],
        "can_cancel": run["ended_at"] is None and run["cancel_by"] is None and (owner or run["requester"] == user_id and "requester" in workflow.get("cancel_by", [])),
        "cancelling": run["ended_at"] is None and run["cancel_by"] is not None,
        "can_pretend": world == "sample" and waits is not None and run["ended_at"] is None,
        "sample": world != "real",
    }


def _form_of(program: Program, workflow: dict, step: str) -> dict:
    """Tên và thứ tự ô ở màn hình BA gắn cho bước này. CSDL không giữ thứ tự các ô của việc được giao."""
    view = program.doc.get("views", {}).get(workflow["steps"].get(step, {}).get("view_id", ""), {})
    return next((b["show"].get("inputs", {}) for b in view.get("blocks", {}).values() if b["kind"] == "form"), {})


def _to_review(engine: sa.Engine, run: sa.RowMapping, t: sa.RowMapping, read: dict[str, dict]) -> dict:
    """Các khối của màn hình gắn với bước này, vẽ bằng đúng số mà bước trước trong hồ sơ đã tính. Tính lại thì người ta
    đồng ý một đằng mà luồng ghi một nẻo. Khối lấy từ tool mà hồ sơ chưa chạy thì bỏ."""
    from .views import rows_of  # views gọi actions, actions gọi work

    view = at(engine, run["release_seq"]).program.doc.get("views", {}).get(_step(engine, {**run, "step": t["step"]}).get("view_id"), {})
    here = t["step"].rpartition("/")[0]
    known = {d["tool"]: d["result"] for step, d in read.items() if step.rpartition("/")[0] == here and d.get("result")}
    found, notes = [], []
    for key, b in sorted(view.get("blocks", {}).items(), key=lambda i: i[1]["order"]):
        if (got := known.get(b.get("source", {}).get("tool"))) is None:
            continue
        rows = rows_of(got["items"] if set(got) == {"items"} else got)
        notes += [n for n in got.get("notes") or [] if n not in notes]
        found.append({"key": key, "kind": b["kind"], "title": b.get("title"), "size": b.get("size", "full"), "show": b["show"], "rows": rows[:MAX_ROWS], "more": len(rows) > MAX_ROWS})
    return {"blocks": found, "notes": notes}


def _review_values(workflow: dict, tasks: list, run: sa.RowMapping, lines: list) -> dict[str, dict]:
    """Ô điền sẵn: số người lập đã nhập, hoặc số bước trước đọc ra để người này kiểm lại."""
    read = {x.data["agent_id"]: x.data["result"] for x in lines if "agent_id" in x.data}
    out = {}
    for t in tasks:
        step = workflow["steps"].get(t["step"], {})
        before = workflow["steps"].get(step.get("review_of", ""), {})
        values = {**run["input"], **read.get(before.get("agent_id"), {})}
        out[str(t["id"])] = {k: values[k] for k in t["fields"] if k in values}
    return out


def _ask(program: Program, workflow: dict, start: dict, book: Book, a: sa.RowMapping, ruled: sa.RowMapping | None) -> dict:
    """Vì sao cần duyệt, và những con số quy tắc đã xét."""
    if a["rule_id"]:
        rule = program.rules.get(a["rule_id"], {})
        why, source, facts = rule.get("message", ""), rule.get("source"), [
            Shown(_fact_label(program, rule.get("facts", {}).get(k, {}), k), _kind(v), v) for k, v in (a["facts"] or {}).items() if not isinstance(v, (dict, list))]
    elif ruled:
        d, rule = ruled["data"], program.rules.get(ruled["data"]["rule_id"], {})
        why, source = d["name"], d.get("source")
        bound = workflow["steps"].get(ruled["step"], {}).get("with", {})
        facts = [Shown(_bound_label(workflow, start, rule, bound, k), rule.get("input", {}).get(k, {}).get("type", _kind(v)), v)
                 for k, v in d["input"].items() if k not in PICKS and not isinstance(v, (dict, list))]
    else:
        why, source, facts = "", None, []
    return {"id": str(a["id"]), "due_at": a["due_at"], "can_return": a["can_return"], "must_say_why": a["rule_id"] is not None, "why": why,
            "source": f"{source['document']}, mục {source['clause']}" if source and "clause" in source else (source or {}).get("document"),
            "level": a["level"] + 1, "levels": len(a["levels"]), "facts": facts,
            "decided": [{"by": d["by"], "decision": d["decision"], "reason": d["reason"], "at": d["at"]} for d in a["decisions"]]}


def _bound_label(workflow: dict, start: dict, rule: dict, bound: dict, key: str) -> str:
    """Tên ô ở quy tắc, không có thì tên ô người lập đã nhập, không có nữa thì tên bước tính ra số đó."""
    if label := rule.get("input", {}).get(key, {}).get("label"):
        return label
    where, _, name = str(bound.get(key, "")).lstrip("$").partition(".")
    fields = start if where == "start" else workflow["steps"].get(where, {}).get("output", {})
    return fields.get(name, {}).get("label") or workflow["steps"].get(where, {}).get("name") or key


def _fact_label(program: Program, fact: dict, key: str) -> str:
    tool = program.catalog.tools.get(fact.get("tool", ""), {})
    out = tool.get("output", {}).get(fact.get("field", ""), {})
    if "entity" in out:
        return program.catalog.entities[out["entity"]]["fields"][out["field"]].get("label", key)
    return tool.get("label", key)


def _kind(v: Any) -> str:
    return "boolean" if isinstance(v, bool) else "money" if isinstance(v, int) else "number" if isinstance(v, float) else "string"


# ---- tên gọi


def _names(c: sa.Connection) -> dict[str, str]:
    return {r.id: r.name for r in c.execute(sa.text("SELECT id, name FROM registry.app_user"))}


def _title(engine: sa.Engine, program: Program, row: sa.RowMapping) -> str:
    return (program.workflows.get(row["workflow_id"]) or at(engine, row["release_seq"]).program.workflows[row["workflow_id"]])["name"]


def _inputs(engine: sa.Engine, row: sa.RowMapping) -> dict:
    """Các ô người lập đã nhập, theo thứ tự ở màn hình có biểu mẫu đó."""
    return start_fields(at(engine, row["release_seq"]).program, row["workflow_id"])


def start_fields(program: Program, workflow_id: str) -> dict:
    fields, shown = program.workflows.get(workflow_id, {}).get("start", {}).get("manual", {}).get("input", {}), start_form(program, workflow_id)
    return {k: {**fields[k], "label": shown.get(k, {}).get("label") or fields[k].get("label", k)} for k in sorted(fields, key=lambda k: shown.get(k, {}).get("order", 999))}


def start_form(program: Program, workflow_id: str) -> dict:
    for view in program.doc.get("views", {}).values():
        for b in view["blocks"].values():
            if b["kind"] == "form" and view.get("methods", {}).get(b["show"].get("submit"), {}).get("run", {}).get("workflow_id") == workflow_id:
                return b["show"].get("inputs", {})
    return {}


def _plain(program: Program, line: Any) -> str:
    """Người làm việc đọc tên bước và tên sự kiện như BA đặt. Tên tool chỉ dành cho BA, ở Studio."""
    if "tool" in line.data and line.step:
        return line.text.replace(f"gọi {line.data['tool']}", f"chạy bước “{line.step}”", 1)
    if line.text.startswith("Nhận sự kiện") and "name" in line.data:
        return f"Nhận tin “{program.catalog.events.get(line.data['name'], {}).get('label', line.data['name'])}”"
    return line.text


def _need_fields(engine: sa.Engine, program: Program, run: sa.RowMapping, t: sa.RowMapping) -> list[dict]:
    """Muốn bỏ qua bước kẹt thì phải nhập tay những số bước sau cần."""
    step = _step(engine, {"release_seq": run["release_seq"], "workflow_id": run["workflow_id"], "step": t["step"]})
    out = program.catalog.tools.get(step.get("tool", ""), {}).get("output", {}) or step.get("output", {})
    found = []
    for k in sorted(t["fields"].get("needs") or []):
        spec = out.get(k, {})
        if "entity" in spec:
            spec = program.catalog.entities[spec["entity"]]["fields"][spec["field"]]
        found.append({"key": k, "label": spec.get("label", k), "type": spec.get("type", "string"), "required": True, "default": None, "pick": None})
    return found


def _step_name(engine: sa.Engine, row: sa.RowMapping) -> str:
    return _step(engine, row).get("name", row["step"].rpartition("/")[2])


def _step(engine: sa.Engine, row: Mapping) -> dict:
    """`goi_con.1/buoc`: bước nằm trong một luồng con."""
    workflows, workflow_id = at(engine, row["release_seq"]).program.workflows, row["workflow_id"]
    *callers, last = row["step"].split("/")
    for name in callers:
        workflow_id = workflows[workflow_id]["steps"][name.rpartition(".")[0]]["workflow_id"]
    return workflows[workflow_id]["steps"].get(last, {})


def _waiting_for(c: sa.Connection, program: Program, run: sa.RowMapping) -> str:
    """Hồ sơ đang chờ ai, nói bằng một câu ngắn."""
    if a := c.execute(sa.text("SELECT levels, level FROM runtime.approval WHERE run_id = :r AND status = 'open' ORDER BY created_at DESC LIMIT 1"), {"r": run["id"]}).mappings().first():
        return "Chờ " + " hoặc ".join(dict.fromkeys(people.label(program, x["role_id"]) for x in a["levels"][a["level"]])) + " duyệt"
    if t := c.execute(sa.text("SELECT kind, role_id, note FROM runtime.task WHERE run_id = :r AND status = 'open' ORDER BY created_at DESC LIMIT 1"), {"r": run["id"]}).mappings().first():
        return f"Bị kẹt, chờ {people.label(program, t['role_id'])} xử lý" if t["kind"] == "stuck" else f"Chờ {people.label(program, t['role_id'])} làm việc được giao"
    if e := c.execute(sa.text("SELECT name FROM runtime.event_wait WHERE run_id = :r AND event_id IS NULL AND seen_at IS NULL LIMIT 1"), {"r": run["id"]}).scalar():
        return f"Chờ báo “{program.catalog.events.get(e, {}).get('label', e)}”"
    return "Đang chạy"


class Book:
    """Tra tên khách, tên hàng một lần cho cả trang. Nguồn không trả lời thì hiện mã."""

    def __init__(self, program: Program, sources: Mapping[str, Adapter], given: list[dict]):
        wanted: dict[str, set[str]] = {k: set() for k in PICKS}
        for values in given:
            for k, v in (values or {}).items():
                if k in PICKS and isinstance(v, str):
                    wanted[k].add(v)
                elif isinstance(v, list):
                    wanted[LINE] |= {x[LINE] for x in v if isinstance(x, dict) and isinstance(x.get(LINE), str)}
        self.names = {k: {x["id"]: x["name"] for x in find(program, sources, k, ids=sorted(ids))} if ids else {} for k, ids in wanted.items()}

    def show(self, fields: dict, values: dict) -> list[Shown]:
        out = []
        for key, spec in fields.items():
            v = values.get(key)
            if v is None or v == "":
                continue
            if key in PICKS:
                v = self.names[key].get(v, v)
            elif spec["type"] == "list" and all(isinstance(x, dict) and LINE in x for x in v):
                v = [{"name": self.names[LINE].get(x[LINE], x[LINE]), "quantity": x.get("quantity")} for x in v]
            out.append(Shown(spec.get("label", key), spec["type"], v))
        return out


def find(program: Program, sources: Mapping[str, Adapter], key: str, q: str | None = None, ids: list[str] | None = None, limit: int = 20) -> list[dict]:
    """Tra danh mục cho ô chọn: [{id, name, hint}]. Nguồn không trả lời thì trống, trừ khi đang tìm theo chữ."""
    entity, name, hint = PICKS[key]
    holder = next((m for m in program.doc["module_instances"].values() if m.get("data", {}).get(entity, {}).get("master")), None)
    if holder is None:
        if ids is None:
            raise NotAllowed("Bản thiết kế chưa khai danh mục này lấy ở phần mềm nào")
        return []
    system = holder["data"][entity].get("system_id", holder["system_id"])
    try:
        if system not in sources:
            raise SourceRefused(f"Chưa có kết nối tới {program.doc['systems'][system]['name']}")
        search = getattr(sources[system], "search", None)
        if ids is None and search:
            rows, q = search(entity, [k for k in (name, hint) if k], (q or "").split(), limit), None
        else:
            rows = sources[system].read(entity, **({key: ids} if ids is not None else {}))
    except (SourceRefused, SourceDown) as e:
        if ids is None:
            raise NotAllowed(str(e)) from e
        return []
    words = (q or "").casefold().split()
    found = [{"id": str(r[key]), "name": r.get(name) or str(r[key]), "hint": (r.get(hint) if hint else None) or str(r[key])} for r in rows]
    return [f for f in found if all(w in f"{f['name']} {f['hint']} {f['id']}".casefold() for w in words)][: None if ids is not None else limit]


def settle(program: Program, sources: Mapping[str, Adapter], fields: dict, data: dict) -> tuple[dict, str | None]:
    """Mã khách, mã hàng AI đưa phải có thật. Đưa mã in trên hàng thay cho mã trong phần mềm thì đổi giúp. Trả (dữ liệu, lời báo thiếu)."""
    out = dict(data)

    def real(key: str, given: set[str]) -> dict[str, str]:
        known = {x["id"]: x["id"] for x in find(program, sources, key, ids=sorted(given))}
        for g in given - set(known) if PICKS[key][2] else ():
            same = [x["id"] for x in find(program, sources, key, q=g) if x["hint"].casefold() == g.casefold()]
            known |= {g: same[0]} if len(same) == 1 else {}
        return known

    for k, f in fields.items():
        if k in PICKS and out.get(k):
            if out[k] not in (known := real(k, {out[k]})):
                return data, f"Không có {'khách' if k == 'customer_id' else 'mặt hàng'} mang mã {out[k]}. Hãy tra lại bằng tool"
            out[k] = known[out[k]]
        elif f["type"] == "list" and out.get(k) and all(isinstance(x, dict) and LINE in x for x in out[k]):
            known = real(LINE, {x[LINE] for x in out[k]})
            if lost := {x[LINE] for x in out[k]} - set(known):
                return data, f"Không có mặt hàng mang mã {', '.join(sorted(lost))}. Hãy tra lại bằng tool"
            out[k] = [{**x, LINE: known[x[LINE]]} for x in out[k]]
    return out, None


def form_fields(fields: dict, shown: dict | None = None) -> list[dict]:
    """Các ô của một biểu mẫu, theo thứ tự BA khai ở màn hình."""
    shown = shown or {}
    order = sorted(fields, key=lambda k: shown.get(k, {}).get("order", 999))
    return [{"key": k, "label": shown.get(k, {}).get("label") or fields[k].get("label", k), "type": fields[k]["type"], "required": fields[k].get("required", False),
             "default": shown.get(k, {}).get("default"), "pick": k if k in PICKS else LINE if fields[k]["type"] == "list" else None} for k in order]
