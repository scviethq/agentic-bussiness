"""Phần dùng chung của các kiểm tra: đi trong bản thiết kế, tra danh mục, gom lỗi."""

from __future__ import annotations

import re

from ..catalog import Catalog

as_list = lambda x: x if isinstance(x, list) else [x]
POOLS = {"ou": "org_units", "sys": "systems", "mi": "module_instances", "role": "roles", "rule": "rules",
         "wf": "workflows", "agent": "agents", "view": "views", "obj": "data_objects", "test": "tests"}
FREE_TEXT = {"label", "name", "title", "performed_by", "text", "message", "description", "instructions", "ask_agent",
             "instruction", "reason", "direct_reason", "unit", "document", "clause"}
PII = {"số điện thoại": r"(?<!\d)(?:0|\+?84)[ .-]?[35789](?:[ .-]?\d){8}(?!\d)", "số CCCD": r"(?<!\d)0\d{11}(?!\d)",
       "email": r"[\w.+-]+@[\w-]+\.[\w.]+"}
DEAD_EDGES = {"expired", "blocked"}  # đi theo các nhánh này thì bước vừa rồi không trả dữ liệu
OPS = {"eq": lambda a, b: a == b, "ne": lambda a, b: a != b, "gt": lambda a, b: a > b, "gte": lambda a, b: a >= b,
       "lt": lambda a, b: a < b, "lte": lambda a, b: a <= b, "in": lambda a, b: a in b}


def strings(node, path=()):
    if isinstance(node, dict):
        for k, v in node.items():
            yield path + ("#key",), k
            yield from strings(v, path + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from strings(v, path + (i,))
    elif isinstance(node, str):
        yield path, node


def edges(step):
    """Các đường ra của một bước: (nhãn, bước tới)."""
    if "next" in step:
        n = step["next"]
        yield from [("next", n)] if isinstance(n, str) else [("next", x) for x in [*n["cases"].values(), n["default"]]]
    yield from step.get("on", {}).items()
    yield from (("branch", b) for b in step.get("branches", []))
    if "on_blocked" in step:
        yield "blocked", step["on_blocked"]


def units_of(doc, ids):
    """Các đơn vị trong ids và mọi đơn vị con. Trống là tất cả."""
    if not ids:
        return set(doc["org_units"])
    got, grew = set(ids), True
    while grew:
        more = {u for u, o in doc["org_units"].items() if o["parent_id"] in got} - got
        got, grew = got | more, bool(more)
    return got


def minutes(v):
    m = re.fullmatch(r"(\d+)(m|h|d|wh|wd)", v) if isinstance(v, str) else None
    return int(m[1]) * {"m": 1, "h": 60, "d": 1440, "wh": 60, "wd": 480}[m[2]] if m else v


def source_of(doc, adapters, mid, entity, field=None):
    """Loại dữ liệu này đọc từ hệ thống nào, bảng và trường nào. Trả (sys_id, adapter, {table, field} hoặc None)."""
    mi = doc["module_instances"][mid]
    feed = mi.get("data", {}).get(entity, {})
    sid = feed.get("system_id", mi["system_id"])
    ad = adapters.get(doc["systems"].get(sid, {}).get("connection", {}).get("platform"))
    where = feed.get("fields", {}).get(field) or (ad or {}).get("entities", {}).get(entity, {}).get("fields", {}).get(field)
    if not where and ad and ad["transport"] == "file":
        where = {"table": entity, "field": field}  # bảng tính nạp theo đúng tên chuẩn
    return sid, ad, where


def feed_of(doc, mid, entity):
    """Bản khai dữ liệu của phân hệ này, không có thì của nơi giữ bản gốc."""
    own = doc["module_instances"][mid].get("data", {}).get(entity)
    return own or next((m["data"][entity] for m in doc["module_instances"].values()
                        if m.get("data", {}).get(entity, {}).get("master")), None)


def workflow_writes(doc, T, wid, seen=()):
    """Luồng này, kể cả luồng con, có ghi dữ liệu hoặc nhắn ra ngoài công ty không."""
    for s in doc.get("workflows", {}).get(wid, {}).get("steps", {}).values():
        if s["type"] == "tool" and T.get(s["tool"], {}).get("risk", "read") != "read":
            return True
        if s["type"] == "notify" and isinstance(s["to"], dict) and "customer_id" in s["to"]:
            return True
        if s["type"] == "subflow" and s["workflow_id"] not in seen and workflow_writes(doc, T, s["workflow_id"], (*seen, wid)):
            return True
    return False


def ruled_tools(doc, T):
    """Tool ghi nằm sau một bước hỏi quy tắc động trong luồng nào đó."""
    out = {}
    for wid, wf in doc.get("workflows", {}).items():
        for s in wf["steps"].values():
            if s["type"] != "rule":
                continue
            seen, todo = set(), [t for _, t in edges(s)]
            while todo:
                n = todo.pop()
                if n in seen or n not in wf["steps"]:
                    continue
                seen.add(n)
                x = wf["steps"][n]
                if x["type"] == "tool" and T.get(x["tool"], {}).get("risk", "read") != "read":
                    out.setdefault(x["tool"], set()).add(wid)
                todo += [t for _, t in edges(x)]
    return out


def block_sources(b):
    return list(b.get("sources", {}).items()) or ([("one", b["source"])] if "source" in b else [])


def target_inputs(doc, T, run):
    """Tham số mà đích của một thao tác nhận. None là không kiểm được."""
    if "tool" in run:
        return T.get(run["tool"], {}).get("input")
    if "workflow_id" in run:
        return doc.get("workflows", {}).get(run["workflow_id"], {}).get("start", {}).get("manual", {}).get("input", {})
    if "open_view_id" in run:
        view = doc.get("views", {}).get(run["open_view_id"], {"blocks": {}})
        forms = [b["show"].get("inputs", {}) for b in view["blocks"].values() if b["kind"] == "form"]
        return {k: {} for part in [*forms, view.get("filters", {})] for k in part}
    return None


def known_columns(doc, adapters, mid):
    """Bảng và trường đã biết của phần mềm nguồn. None là chưa có bản khai để đối chiếu."""
    if mid not in doc["module_instances"]:
        return None
    sid = doc["module_instances"][mid]["system_id"]
    ad = adapters.get(doc["systems"].get(sid, {}).get("connection", {}).get("platform"))
    if not ad or ad["transport"] == "file":
        return None
    out = {t: set(f) for t, f in ad.get("personal", {}).items()}
    for e in ad["entities"].values():
        for w in e.get("fields", {}).values():
            out.setdefault(w["table"], set()).add(w["field"])
    for m in doc["module_instances"].values():
        for f in m.get("data", {}).values():
            if f.get("system_id", m["system_id"]) == sid:
                for w in f.get("fields", {}).values():
                    out.setdefault(w["table"], set()).add(w["field"])
    return out


class Checker:
    """Một lượt kiểm: bản thiết kế, danh mục, và các lỗi đã thấy."""

    def __init__(self, doc: dict, catalog: Catalog):
        self.doc, self.catalog, self.found = doc, catalog, []

    def add(self, code: str, message: str) -> None:
        if (code, message) not in self.found:
            self.found.append((code, message))

    def tool_at(self, where: str, name: str, mid: str | None, want: str | None = None) -> dict | None:
        """Tool có thật, gọi ở đúng loại phân hệ. Trả khai báo tool."""
        T, MI, add = self.catalog.tools, self.doc["module_instances"], self.add
        if name not in T:
            add("K01", f"{where}: không có tool {name}")
            return None
        if mid in MI and MI[mid]["type"] != name.split(".")[0]:
            add("K01", f"{where}: {name} không thuộc phân hệ {MI[mid]['code']}")
        if want and T[name]["risk"] != "read":
            add(want, f"{where}: {name} không phải tool đọc")
        return T[name]

    def inputs(self, where: str, given: dict, wants: dict, strict: bool = True) -> None:
        add = self.add
        for k in given:
            if k not in wants:
                add("K03", f"{where}: bên nhận không có tham số {k}")
        for k, v in wants.items():
            if strict and v.get("required") and k not in given:
                add("K03", f"{where}: thiếu tham số bắt buộc {k}")
