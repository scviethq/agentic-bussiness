"""Tổ chức, component system, tham số, nơi giữ dữ liệu, agent, dữ liệu cá nhân."""

from __future__ import annotations

import re

from .common import Checker, OPS, FREE_TEXT, PII, POOLS, known_columns, minutes, source_of, strings, units_of


def references(ck: Checker) -> None:
    """K01: định danh, tham số có tồn tại; K15: dữ liệu người thật."""
    doc = ck.doc
    PARAMS = doc.get("params", {})
    ROLES = doc.get("roles", {})
    add = ck.add
    duties = {d for r in ROLES.values() for d in r.get("duties", {})}
    ext = {x for s in doc["systems"].values() for x in s.get("external_roles", {})}
    for path, s in strings({k: v for k, v in doc.items() if k not in ("layout", "business")}):
        at = ".".join(map(str, path))
        m = re.fullmatch(r"(ou|sys|mi|role|rule|wf|agent|view|duty|xr|obj|test)_[a-z0-9_]+", s)
        if m and path[-1] not in FREE_TEXT and not re.search(r"_ids?$", s) and not (path[-1] == "#key" and path[-2:-1] in (("steps",), ("ends",), ("blocks",), ("methods",))):
            pool = duties if m[1] == "duty" else ext if m[1] == "xr" else doc.get(POOLS[m[1]], {})
            if s not in pool:
                add("K01", f"{at}: không có {s}")
        if s.startswith("$params.") and s[8:] not in PARAMS:
            add("K01", f"{at}: không có tham số {s[8:]}")
        for what, pat in PII.items():
            if re.search(pat, s):
                add("K15", f"{at}: có vẻ chứa {what} thật")
    for sid in doc.get("layout", {}):
        base, _, step = sid.partition(".")
        pool = doc.get(POOLS[base.split("_")[0]], {})
        if base not in pool or step and step not in pool[base]["steps"]:
            add("K01", f"layout: không có {sid}")
    policy = doc["business"].get("approval_policy", {}).get("owner_role_id")
    if policy and policy not in ROLES:
        add("K01", f"business.approval_policy: không có {policy}")


def organization(ck: Checker) -> None:
    """K01, K05, K16: cây tổ chức, mã, tham số."""
    doc = ck.doc
    MI = doc["module_instances"]
    SYS = doc["systems"]
    OU = doc["org_units"]
    PARAMS = doc.get("params", {})
    add = ck.add
    roots = [u for u, o in OU.items() if o["parent_id"] is None]
    if len(roots) != 1:
        add("K01", f"org_units: cây phải có đúng một gốc, đang có {len(roots)}")
    if roots and units_of(doc, roots) != set(OU):
        add("K01", "org_units: có đơn vị quay vòng, không nối tới gốc")
    codes = [m["code"] for m in MI.values()]
    for c in {c for c in codes if codes.count(c) > 1}:
        add("K01", f"module_instances: mã {c} bị trùng")
    for sid, s in SYS.items():
        if not s["name"].strip():
            add("K16", f"{sid}: chưa đặt tên")
    kinds = {"number": (int, float), "percent": (int, float), "money": (int, float), "boolean": bool, "duration": str, "time": str}
    for pid, p in PARAMS.items():
        v = p["default"]
        good = kinds.get(p["type"])
        if good and (not isinstance(v, good) or isinstance(v, bool) and p["type"] != "boolean"):
            add("K01", f"params.{pid}: mặc định sai kiểu {p['type']}")
        elif p["type"] == "duration" and minutes(v) == v or p["type"] == "time" and not re.fullmatch(r"\d\d:\d\d", v):
            add("K01", f"params.{pid}: mặc định sai kiểu {p['type']}")
        elif isinstance(v, (int, float)) and not p.get("min", v) <= v <= p.get("max", v):
            add("K01", f"params.{pid}: mặc định nằm ngoài khoảng cho phép")
        elif "options" in p and v not in p["options"] or p["type"] == "choice" and "options" not in p:
            add("K01", f"params.{pid}: mặc định không nằm trong danh sách chọn")
    for cid, c in doc.get("param_checks", {}).items():
        if c["left"] not in PARAMS or c["right"] not in PARAMS:
            add("K01", f"{cid}: dùng tham số không có")
            continue
        a, b = (minutes(PARAMS[c[k]]["default"]) for k in ("left", "right"))
        if type(a) is not type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float))) or not OPS[c["op"]](a, b):
            add("K01", f"{cid}: giá trị mặc định đã vi phạm: {c['message']}")
    hours = doc["business"].get("working_time")
    if hours and hours["end"] <= hours["start"]:
        add("K05", "business.working_time: giờ kết thúc phải sau giờ bắt đầu")
    if "working_time" not in doc["business"]:
        for path, s in strings({k: doc.get(k, {}) for k in ("workflows", "rules", "params")}):
            if re.fullmatch(r"[0-9]+w[hd]", s):
                add("K05", f"{'.'.join(map(str, path))}: dùng giờ làm việc mà business chưa khai working_time")


def masters(ck: Checker) -> None:
    """K23: nơi giữ bản gốc, theo từng đơn vị."""
    doc = ck.doc
    EN = ck.catalog.entities
    MI = doc["module_instances"]
    OU = doc["org_units"]
    add = ck.add
    feeds = {}
    for mid, mi in MI.items():
        for kind, feed in mi.get("data", {}).items():
            if kind not in EN:
                add("K01", f"{mid}: không gói phân hệ nào định nghĩa loại dữ liệu {kind}")
            feeds.setdefault(kind, []).append((mid, bool(feed.get("master"))))
    for kind, got in feeds.items():
        own = [m for m, is_master in got if is_master]
        if not own:
            add("K23", f"{kind}: chưa có nơi nào giữ bản gốc")
        elif EN.get(kind, {}).get("shared") and len(own) > 1:
            add("K23", f"{kind}: dùng chung cả doanh nghiệp nhưng có {len(own)} nơi giữ bản gốc")
        else:
            taken = {}
            for m in own:
                for u in units_of(doc, MI[m].get("org_unit_ids")):
                    if u in taken:
                        add("K23", f"{kind}: đơn vị {OU[u]['name'] if u in OU else u} có hai nơi giữ bản gốc, {MI[taken[u]]['code']} và {MI[m]['code']}")
                        break
                    taken[u] = m
            for m, is_master in got:
                if not is_master and not units_of(doc, MI[m].get("org_unit_ids")) & set(taken):
                    add("K23", f"{kind}: {MI[m]['code']} chỉ đọc bản sao mà đơn vị của nó chưa có nơi nào giữ bản gốc")


def agents(ck: Checker) -> None:
    """K01, K17, K20: tool của agent."""
    doc = ck.doc
    adapters = ck.catalog.adapters
    MI = doc["module_instances"]
    add = ck.add
    tool_at = ck.tool_at
    for aid, agent in doc.get("agents", {}).items():
        types = {MI[m]["type"]: m for m in agent["module_instance_ids"] if m in MI}
        for name in agent["tools"]:
            tool = tool_at(aid, name, types.get(name.split(".")[0]), "K17")
            if tool and name.split(".")[0] not in types:
                add("K01", f"{aid}: {name} cần một phân hệ {name.split('.')[0]} trong module_instance_ids")
            elif tool:
                for f, o in tool["output"].items():
                    if "entity" not in o:
                        continue
                    _, ad, where = source_of(doc, adapters, types[name.split(".")[0]], o["entity"], o["field"])
                    if ad and not where:
                        add("K20", f"{aid}: {name}.{f} chưa nối được tới trường nào của {ad['name']}, nên không biết có phải dữ liệu cá nhân không")


def personal_data(ck: Checker) -> None:
    """K13: khai báo dữ liệu cá nhân trỏ tới bảng, trường có thật."""
    doc = ck.doc
    adapters = ck.catalog.adapters
    add = ck.add
    for oid, o in doc.get("data_objects", {}).items():
        for f, decl in o["fields"].items():
            if "person" in decl and decl["person"] not in o.get("people", {}):
                add("K13", f"{oid}.{f}: chưa khai người {decl['person']}")
        known = known_columns(doc, adapters, o["module_instance_id"])
        if known is None:
            continue
        if o["table"] not in known:
            add("K13", f"{oid}: phần mềm nguồn không có bảng {o['table']}")
            continue
        for f in [*o["fields"], *(p["key"] for p in o.get("people", {}).values())]:
            if f not in known[o["table"]]:
                add("K13", f"{oid}: bảng {o['table']} không có trường {f}")
