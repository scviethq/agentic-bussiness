"""Kiểm schema, ví dụ và các ca sai của bản thiết kế.

Chạy ở gốc kho:  uv run --no-project --with 'jsonschema>=4.21' python schemas/check.py
Kiểm một bản thiết kế khác:  ... python schemas/check.py duong/dan/toi/file.json

Đây là công cụ kiểm tài liệu, chưa phải bộ kiểm tra của sản phẩm. Nó làm các mã chỉ cần đọc
bản thiết kế là biết. Các mã cần bản chạy hoặc người dùng thật (K06, K07, K09, K11, K14, K22)
thuộc lát 1 trở đi.
"""
import copy, json, pathlib, re, sys
import jsonschema
from referencing import Registry, Resource

ROOT = pathlib.Path(__file__).parent
V1 = ROOT / "blueprint" / "v1"
load = lambda p: json.loads(p.read_text(encoding="utf-8"))
as_list = lambda x: x if isinstance(x, list) else [x]
POOLS = {"ou": "org_units", "sys": "systems", "mi": "module_instances", "role": "roles", "rule": "rules",
         "wf": "workflows", "agent": "agents", "view": "views", "obj": "data_objects", "test": "tests"}
FREE_TEXT = {"label", "name", "title", "performed_by", "text", "message", "description", "instructions", "ask_agent",
             "instruction", "reason", "direct_reason", "unit", "document", "clause"}
PII = {"số điện thoại": r"(?<!\d)(?:0|\+?84)[ .-]?[35789](?:[ .-]?\d){8}(?!\d)", "số CCCD": r"(?<!\d)0\d{11}(?!\d)",
       "email": r"[\w.+-]+@[\w-]+\.[\w.]+"}
DEAD_EDGES = {"expired", "blocked"}  # đi theo các nhánh này thì bước vừa rồi không trả dữ liệu


def load_modules(folder=ROOT / "module" / "v1" / "modules"):
    """Gộp mọi gói phân hệ thành một danh mục: tool và sự kiện theo tên đầy đủ, loại dữ liệu theo tên."""
    cat = {"tools": {}, "events": {}, "entities": {}, "dup": []}
    for m in map(load, sorted(folder.glob("*.json"))):
        for part in ("tools", "events"):
            cat[part].update({f"{m['key']}.{k}": v for k, v in m.get(part, {}).items()})
        for k, v in m["entities"].items():
            if k in cat["entities"]:
                cat["dup"].append(k)
            cat["entities"][k] = v
    return cat


def load_adapters(folder=ROOT / "adapter" / "v1" / "adapters"):
    return {d["key"]: d for d in map(load, sorted(folder.glob("*.json")))}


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


def semantic(doc, cat, adapters=None):
    """Các lỗi phải chặn. Trả danh sách (mã kiểm tra, lời báo)."""
    err = []
    add = lambda code, msg: (code, msg) in err or err.append((code, msg))
    T, EV, EN = cat["tools"], cat["events"], cat["entities"]
    adapters = load_adapters() if adapters is None else adapters
    MI, SYS, OU, PARAMS = doc["module_instances"], doc["systems"], doc["org_units"], doc.get("params", {})
    RULES, WFS, VIEWS, ROLES = (doc.get(k, {}) for k in ("rules", "workflows", "views", "roles"))
    duties = {d for r in ROLES.values() for d in r.get("duties", {})}
    ext = {x for s in SYS.values() for x in s.get("external_roles", {})}

    # ---- K01: định danh, tool, tham số có tồn tại; K15: dữ liệu người thật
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

    def tool_at(where, name, mid, want=None):
        """Tool có thật, gọi ở đúng loại phân hệ. Trả khai báo tool."""
        if name not in T:
            add("K01", f"{where}: không có tool {name}")
            return None
        if mid in MI and MI[mid]["type"] != name.split(".")[0]:
            add("K01", f"{where}: {name} không thuộc phân hệ {MI[mid]['code']}")
        if want and T[name]["risk"] != "read":
            add(want, f"{where}: {name} không phải tool đọc")
        return T[name]

    def inputs(where, given, wants, strict=True):
        for k in given:
            if k not in wants:
                add("K03", f"{where}: bên nhận không có tham số {k}")
        for k, v in wants.items():
            if strict and v.get("required") and k not in given:
                add("K03", f"{where}: thiếu tham số bắt buộc {k}")

    # ---- K01: cây tổ chức, mã, tham số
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
    if "working_time" not in doc["business"]:
        for path, s in strings({k: doc.get(k, {}) for k in ("workflows", "rules", "params")}):
            if re.fullmatch(r"[0-9]+w[hd]", s):
                add("K05", f"{'.'.join(map(str, path))}: dùng giờ làm việc mà business chưa khai working_time")

    # ---- K23: nơi giữ bản gốc, theo từng đơn vị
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

    # ---- quy tắc
    for rid, rule in RULES.items():
        if rule["kind"] == "dynamic" and rule["rows"][-1]["when"]:
            add("K04", f"{rid} thiếu dòng mặc định ở cuối")
        inp, facts, calc = rule.get("input", {}), rule.get("facts", {}), rule.get("calc", {})
        known = {"input": inp, "facts": facts, "params": PARAMS}
        for path, s in strings({k: rule[k] for k in ("facts", "calc", "rows", "when") if k in rule}):
            if s.startswith("$"):
                root, *rest = s[1:].split(".")
                if root not in known or not rest or rest[0] not in known[root]:
                    add("K03", f"{rid}.{'.'.join(map(str, path))}: không có {s}")
        names = {*inp, *facts, *calc}
        for name, c in calc.items():
            for a in next(iter(c.values())):
                if isinstance(a, str) and a[0] != "$" and a not in names:
                    add("K03", f"{rid}.calc.{name}: không có {a}")
        for cond in [r["when"] for r in rule.get("rows", [])] + [rule.get("when", {})]:
            for name in cond:
                if name not in names:
                    add("K01", f"{rid}: điều kiện dùng {name} chưa khai")
        for name, f in facts.items():
            where = f"{rid}.facts.{name}"
            tool = tool_at(where, f["tool"], f["module_instance_id"], "K01")
            if not tool:
                continue
            inputs(where, f.get("with", {}), tool["input"])
            if f["field"] not in tool["output"]:
                add("K03", f"{where}: {f['tool']} không trả trường {f['field']}")
            if f["module_instance_id"] in MI and "max_age" not in f and any(
                    (feed_of(doc, f["module_instance_id"], e) or {}).get("mode") == "synced" for e in tool.get("reads", [])):
                add("K28", f"{where}: số liệu đồng bộ theo chu kỳ mà chưa ghi max_age")
        for name in as_list(rule.get("on_tool", [])):
            if name not in T:
                add("K01", f"{rid}: không có tool {name}")
                continue
            if T[name]["risk"] == "read":
                add("K01", f"{rid}: {name} là tool đọc, quy tắc cứng canh tool ghi")
            for k in inp:
                if k not in T[name]["input"]:
                    add("K03", f"{rid}: {name} không nhận tham số {k} nên quy tắc không có số để xét")
            for mid in rule.get("module_instance_ids", []):
                if mid in MI and MI[mid]["type"] not in {x.split(".")[0] for x in as_list(rule["on_tool"])}:
                    add("K01", f"{rid}: không tool nào thuộc phân hệ {MI[mid]['code']}")
        base = RULES.get(rule.get("replaces", ""))
        if base and (base["kind"] != "dynamic" or set(base.get("input", {})) != set(inp) or "replaces" in base):
            add("K24", f"{rid}: chỉ thay được một quy tắc động chung có cùng dữ liệu vào")

    # ---- K24: hai quy tắc cùng trả lời một câu hỏi, cùng chỗ, cùng mức cụ thể
    dyn = [(r, x) for r, x in RULES.items() if x["kind"] == "dynamic"]
    level = lambda x: ("org_unit_ids" in x, bool(x.get("module_instance_ids")))
    span = lambda x: (x.get("effective_from", "0"), x.get("effective_to", "9"))
    for i, (a, x) in enumerate(dyn):
        for b, y in dyn[i + 1:]:
            if x.get("replaces", a) != y.get("replaces", b) or level(x) != level(y):
                continue
            same_mi = not x.get("module_instance_ids") or not y.get("module_instance_ids") or set(x["module_instance_ids"]) & set(y["module_instance_ids"])
            same_ou = set(x.get("org_unit_ids", [""])) & set(y.get("org_unit_ids", [""]))
            if same_mi and same_ou and max(span(x)[0], span(y)[0]) <= min(span(x)[1], span(y)[1]):
                add("K24", f"{a} và {b} cùng mức cụ thể mà chồng nhau")

    # ---- agent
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

    # ---- luồng
    ruled = ruled_tools(doc, T)
    starters = {}  # luồng → vai trò bắt đầu được
    for rid, role in ROLES.items():
        for d in role.get("duties", {}).values():
            if "workflow_id" in d:
                starters.setdefault(d["workflow_id"], set()).add(rid)
        for vid in role.get("menu", {}):
            for m in VIEWS.get(vid, {}).get("methods", {}).values():
                if "workflow_id" in m["run"]:
                    starters.setdefault(m["run"]["workflow_id"], set()).add(rid)

    def can_write(rid, mid, name):
        role = ROLES.get(rid, {})
        for sa in role.get("system_access", {}).values():
            if sa.get("tools", {}).get(name) == "deny":
                return False
            if sa.get("tools", {}).get(name) == "allow" or sa["module_access"].get(mid) == "write":
                return True
        return False

    for wid, wf in WFS.items():
        steps, ends, first = wf["steps"], wf["ends"], wf["first"]
        for n in set(steps) & set(ends):
            add("K01", f"{wid}: {n} vừa là bước vừa là điểm kết thúc")
        state, order = {}, []

        def walk(n):
            if n in ends:
                return
            if n not in steps:
                add("K01", f"{wid}: không có bước {n}")
            elif state.get(n) == 1:
                add("K02", f"{wid}: quay vòng ở bước {n}")
            elif not state.get(n):
                state[n] = 1
                for _, t in [*edges(steps[n]), *([("join", steps[n]["join"])] if "join" in steps[n] else [])]:
                    walk(t)
                state[n] = 2
                order.insert(0, n)

        walk(first)
        for name in steps:
            if name not in state:
                add("K02", f"{wid}: không đường nào tới bước {name}")
        if any(m.startswith((f"{wid}: quay vòng", f"{wid}: không có bước")) for _, m in err):
            continue  # sơ đồ hỏng thì chưa xét được dữ liệu

        # Dữ liệu chắc chắn đã có khi tới mỗi bước
        have, joins = {first: set()}, {s["join"]: s["branches"] for s in steps.values() if s["type"] == "parallel"}

        def reach(n, stop, acc):
            if n in steps and n != stop and n not in acc:
                acc.add(n)
                for _, t in edges(steps[n]):
                    reach(t, stop, acc)
            return acc

        for n in order:
            incoming = {p: have[p] | ({p} if not {e for e, t in edges(steps[p]) if t == n} & DEAD_EDGES else set())
                        for p in order if p in have and any(t == n for _, t in edges(steps[p]))}
            if n in joins:  # điểm gộp: mọi nhánh đều đã xong
                groups = [[v for p, v in incoming.items() if p in reach(b, n, set())] for b in joins[n]]
                have[n] = set().union(*(set.intersection(*g) for g in groups if g))
            elif incoming:
                have[n] = set.intersection(*incoming.values())
        start = wf["start"]
        start_fields = start.get("manual", {}).get("input", {})
        if "event" in start:
            e = start["event"]
            start_fields = EV.get(e["name"], {}).get("payload", {})
            if e["name"] not in EV:
                add("K01", f"{wid}: không có sự kiện {e['name']}")

        def fields(n):
            s = steps[n]
            if s["type"] == "tool":
                out = T.get(s["tool"], {}).get("output", {})
                return {"items", *(f"all_{k}" for k, o in out.items() if o.get("type") == "boolean")} if "for_each" in s else set(out)
            if s["type"] == "rule":
                r = RULES.get(s["rule_id"], {})
                rows = [r, *(x for x in RULES.values() if x.get("replaces") == s["rule_id"])]
                vals = [set(row["then"].get("values", {})) for x in rows for row in x.get("rows", [])]
                return {"action", "levels", "values"} | set().union(*vals)
            if s["type"] == "wait_event":
                return set(EV.get(s["event"], {}).get("payload", {}))
            return {"approval": {"outcome", "approver", "reason"}, "subflow": {"end"}}.get(s["type"], set(s.get("output", {})))

        def check_refs(where, node, at, item=False):
            for _, s in strings(node):
                if not s.startswith("$"):
                    continue
                root, *rest = s[1:].split(".")
                if root == "params" or root == "item" and item:
                    continue
                if root == "start":
                    if not rest or rest[0] not in start_fields:
                        add("K03", f"{where}: lúc bắt đầu không có {s}")
                elif root not in steps:
                    add("K03", f"{where}: không có bước {root}")
                elif root not in have.get(at, set()):
                    add("K03", f"{where}: có đường tới đây mà bước {root} chưa chạy xong")
                elif rest and rest[0] not in fields(root):
                    add("K03", f"{where}: bước {root} không trả trường {rest[0]}")

        def check_person(where, who, at):
            kind, _, n = who.partition(":")
            if n and (n not in steps or steps[n]["type"] != {"performer": "human_task", "approver": "approval"}[kind]):
                add("K01", f"{where}: {who} không trỏ tới một bước {'giao việc' if kind == 'performer' else 'duyệt'}")
            elif n and at and n not in have.get(at, set()):
                add("K03", f"{where}: có đường tới đây mà bước {n} chưa có người làm")

        for who in wf.get("cancel_by", []):
            check_person(f"{wid}.cancel_by", who, None)
        dirty = {n: {n} for n, s in steps.items() if s["type"] == "agent"}  # bước → các agent có dữ liệu chảy vào mà chưa ai kiểm
        for n in order:
            s, where = steps[n], f"{wid}.{n}"
            check_refs(where, {k: v for k, v in s.items() if k not in ("text", "for_each")}, n, "for_each" in s)
            if "for_each" in s:
                check_refs(where, s["for_each"], n)
            if isinstance(s.get("next"), dict) and s["next"]["field"] not in fields(n):
                add("K03", f"{where}: rẽ nhánh theo {s['next']['field']} mà bước này không trả")
            wants, given = None, s.get("with", {})
            if s["type"] == "tool":
                tool = tool_at(where, s["tool"], s["module_instance_id"])
                wants = tool and tool["input"]
                undo = s.get("undo")
                if isinstance(undo, str) and undo not in T:
                    add("K01", f"{where}: không có tool hoàn tác {undo}")
                check_person(where, s["as"], n)
                if tool and tool["risk"] != "read":
                    kind, _, by = s["as"].partition(":")
                    who = {steps[by].get("role_id")} if kind == "performer" and by in steps else starters.get(wid, set()) if kind == "requester" else set()
                    for r in who - {None}:
                        if not can_write(r, s["module_instance_id"], s["tool"]):
                            add("K19", f"{where}: {ROLES[r]['label'] if r in ROLES else r} đứng tên nhưng không có quyền ghi {s['tool']}")
            elif s["type"] == "rule":
                r = RULES.get(s["rule_id"], {})
                wants = r.get("input", {})
                if r.get("kind") == "hard":
                    add("K01", f"{where}: {s['rule_id']} là quy tắc cứng, tự chạy ở cổng tool, không hỏi trong luồng")
            elif s["type"] == "subflow":
                wants = WFS.get(s["workflow_id"], {}).get("start", {}).get("manual", {}).get("input", {})
            elif s["type"] == "wait_event":
                if s["event"] not in EV:
                    add("K01", f"{where}: không có sự kiện {s['event']}")
                for k in s["match"]:
                    if k not in EV.get(s["event"], {}).get("payload", {}):
                        add("K03", f"{where}: sự kiện {s['event']} không có trường {k}")
            elif s["type"] == "approval" and "return_to" in s:
                back = s["return_to"]["step"]
                if steps.get(back, {}).get("type") != "human_task" or back not in have.get(n, set()):
                    add("K01", f"{where}: return_to phải trỏ về một bước giao việc đã qua, {back} thì không")
            elif s["type"] == "human_task":
                if "review_of" in s and steps.get(s["review_of"], {}).get("type") != "agent":
                    add("K01", f"{where}: review_of phải trỏ tới một bước agent")
                if "review_of" in s and "output" not in s:
                    add("K03", f"{where}: người kiểm lại phải có output, nếu không bước sau không có dữ liệu đã kiểm để dùng")
                view = VIEWS.get(s.get("view_id"), {})
                for b in view.get("blocks", {}).values():
                    if b["kind"] == "form" and "output" in s:
                        for k in set(s["output"]) - set(b["show"].get("inputs", {})):
                            add("K03", f"{where}: màn hình {s['view_id']} không có ô nhập {k}")
            elif s["type"] == "notify":
                if isinstance(s["to"], str):
                    check_person(where, s["to"], n)
                for k in re.findall(r"\{([^{}]*)\}", s["text"]):
                    if k not in given:
                        add("K03", f"{where}: nội dung có {{{k}}} mà with không có")
            if wants is not None:
                inputs(where, given, wants)
            # K17: dữ liệu agent đọc chảy tới đâu
            if s["type"] == "human_task":
                continue
            node = {k: v for k, v in s.items() if k in ("with", "for_each", "to", "match")}
            flow = {a for _, x in strings(node) if x.startswith("$") for a in dirty.get(x[1:].split(".")[0], ())}
            if s["type"] != "agent" and flow:
                dirty[n] = flow
            out = (s["type"] == "tool" and T.get(s["tool"], {}).get("risk", "read") != "read"
                   or s["type"] == "subflow" and workflow_writes(doc, T, s["workflow_id"], (wid,))
                   or s["type"] == "notify" and isinstance(s["to"], dict) and "customer_id" in s["to"])
            for a in flow if out else ():
                add("K17", f"{wid}: bước {n} dùng dữ liệu agent đọc ở {a} mà chưa có người kiểm")
            if s["type"] == "agent":  # không đường nào từ agent tới lệnh ghi mà né được người kiểm
                seen, todo = set(), [t for _, t in edges(s)]
                while todo:
                    x = todo.pop()
                    if x in seen or x not in steps or steps[x].get("review_of") == n:
                        continue
                    seen.add(x)
                    y = steps[x]
                    if y["type"] == "tool" and T.get(y["tool"], {}).get("risk", "read") != "read" or y["type"] == "subflow" and workflow_writes(doc, T, y["workflow_id"], (wid,)):
                        add("K17", f"{wid}: có đường từ agent {n} tới bước ghi {x} mà không qua người kiểm")
                    todo += [t for _, t in edges(y)] + ([y["join"]] if "join" in y else [])

    # ---- màn hình
    used_fields = {"metric": ("value", "target", "compare_to"), "chart": ("x", "limit_line"), "table": ("group_by",),
                   "calendar": ("title", "start", "end", "person", "status"), "board": ("column", "title"),
                   "gantt": ("row", "title", "start", "end", "status", "progress", "depends_on", "due")}
    for vid, view in VIEWS.items():
        methods, filters = view.get("methods", {}), view.get("filters", {})
        outputs = {}
        for bid, b in view["blocks"].items():
            show, where = b["show"], f"{vid}.{bid}"
            for side, src in block_sources(b):
                tool = tool_at(where, src["tool"], src.get("module_instance_id", view["module_instance_id"]), "K18")
                if not tool:
                    continue
                outputs[bid, side] = tool["output"]
                inputs(where, src.get("with", {}), tool["input"])
                for _, s in strings(src.get("with", {})):
                    if s.startswith("$") and s.split(".")[0] != "$params" and (s.split(".")[0] != "$filters" or s[9:] not in filters):
                        add("K03", f"{where}: không có {s}")
                used = [show[f] for f in used_fields.get(b["kind"], ()) if f in show]
                used += list(show.get("columns", {})) + list(show.get("series", {})) + list(show.get("fields", {}))
                if b["kind"] == "compare":
                    used = [p[side] for p in [*show["match"].values(), *show["values"].values()]]
                for f in used:
                    if f not in tool["output"]:
                        add("K18", f"{where}: {src['tool']} không trả trường {f}")
            if b["kind"] == "form":
                run = methods.get(show["submit"], {}).get("run")
                if not run:
                    add("K18", f"{where}: không có thao tác {show['submit']}")
                    continue
                wants = target_inputs(doc, T, run)
                if wants is not None:
                    inputs(where, show.get("inputs", {}), wants)
        for mid, m in methods.items():
            where, block, run = f"{vid}.{mid}", m["on"].get("block"), m["run"]
            if block and block not in view["blocks"]:
                add("K18", f"{where}: không có khối {block}")
            if "export" in run and run["export"] not in view["blocks"]:
                add("K18", f"{where}: không có khối {run['export']}")
            if "tool" in run:
                tool = tool_at(where, run["tool"], m.get("module_instance_id", view["module_instance_id"]))
                if tool and tool["risk"] == "workflow_only":
                    add("K19", f"{where}: {run['tool']} chỉ dành cho luồng")
                elif run["tool"] in ruled and "direct_reason" not in m:
                    add("K26", f"{where}: {run['tool']} phải qua quy tắc trong luồng {', '.join(sorted(ruled[run['tool']]))}; hãy cho nút bắt đầu luồng, hoặc ghi direct_reason")
            wants = target_inputs(doc, T, run)
            if wants is not None:
                inputs(where, m.get("with", {}), wants, strict=False)
            for _, s in strings(m.get("with", {})):
                if not s.startswith("$"):
                    continue
                root, _, f = s[1:].partition(".")
                side = {"row": "one", "left": "left", "right": "right"}.get(root)
                ok = (f in outputs.get((block, side), {}) if side else f in filters if root == "filters"
                      else f in ("start", "end", "row", "column") if root == "event" else root == "params")
                if not ok:
                    add("K03", f"{where}: không có {s}")

    # ---- vai trò: quyền và màn hình
    for rid, role in ROLES.items():
        access, denied = {}, set()
        for sid, sa in role.get("system_access", {}).items():
            access.update(sa["module_access"])
            denied |= {t for t, v in sa.get("tools", {}).items() if v == "deny"}
            for x in sa["external_role_ids"]:
                if sid in SYS and x not in SYS[sid].get("external_roles", {}):
                    add("K01", f"{rid}: {x} không phải vai trò của {sid}")
            for mid in sa["module_access"]:
                if mid in MI and sid not in {MI[mid]["system_id"], *(f.get("system_id") for f in MI[mid].get("data", {}).values())}:
                    add("K01", f"{rid}: {mid} không nằm trong {sid}")
            for t in sa.get("tools", {}):
                if t not in T:
                    add("K01", f"{rid}: không có tool {t}")
        for vid in role.get("menu", {}):
            view = VIEWS.get(vid, {"blocks": {}})
            for bid, b in view["blocks"].items():
                for _, src in block_sources(b):
                    mi = src.get("module_instance_id", view["module_instance_id"])
                    if mi not in access:
                        add("K19", f"{rid} thấy {vid}.{bid} nhưng không được đọc {mi}")
                    if src["tool"] in denied:
                        add("K19", f"{rid} thấy {vid}.{bid} nhưng bị cấm dùng {src['tool']}")
        for cid, card in role.get("home", {}).items():
            if card["block"] not in VIEWS.get(card["view_id"], {}).get("blocks", {}):
                add("K18", f"{rid}.home.{cid}: không có khối {card['block']}")
        for did, d in role.get("duties", {}).items():
            for mid in d["module_instance_ids"]:
                if role.get("system_access") and mid not in access:
                    add("K19", f"{rid}.{did}: làm việc ở {mid} mà không có quyền ở đó")

    # ---- K13: khai báo dữ liệu cá nhân trỏ tới bảng, trường có thật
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
    return err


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


def notices(doc, cat, adapters):
    """Các cảnh báo, không chặn: K08, K10, K12, K13 và K20 khi chưa đối chiếu được, K19b, K21, K27."""
    out = []
    add = lambda code, msg: (code, msg) in out or out.append((code, msg))
    T, EN, MI, SYS = cat["tools"], cat["entities"], doc["module_instances"], doc["systems"]
    for rid, r in doc.get("rules", {}).items():
        if "source" not in r:
            add("K10", f"{rid}: chưa ghi điều khoản gốc")
        asked = {s["rule_id"] for w in doc.get("workflows", {}).values() for s in w["steps"].values() if s["type"] == "rule"}
        if r["kind"] == "dynamic" and r.get("replaces", rid) not in asked:
            add("K27", f"{rid}: không luồng nào hỏi quy tắc này nên nó không có tác dụng")
    for wid, w in doc.get("workflows", {}).items():
        stops = any(e.get("undo") for e in w["ends"].values())
        for n, s in w["steps"].items():
            if stops and s["type"] == "tool" and T.get(s["tool"], {}).get("risk", "read") != "read" and "undo" not in s:
                add("K08", f"{wid}.{n}: luồng có điểm dừng cần lùi mà bước ghi này không có cách lùi")
    # K12: trường cá nhân đã biết mà chưa khai
    declared = {(MI[o["module_instance_id"]]["system_id"], o["table"], f) for o in doc.get("data_objects", {}).values() for f in o["fields"]}
    use = {(m, e) for m, x in MI.items() for e in x.get("data", {})}
    for a in doc.get("agents", {}).values():
        for t in a["tools"]:
            for m in a["module_instance_ids"]:
                if MI[m]["type"] == t.split(".")[0]:
                    use |= {(m, o["entity"]) for o in T[t]["output"].values() if "entity" in o}
    for m, e in sorted(use):
        for f, spec in EN.get(e, {}).get("fields", {}).items():
            sid, ad, where = source_of(doc, adapters, m, e, f)
            if "personal" in spec and ad and where and ad["transport"] != "file" and (sid, where["table"], where["field"]) not in declared:
                add("K12", f"{SYS[sid]['name']}: {where['table']}.{where['field']} có vẻ là dữ liệu cá nhân mà chưa khai, sẽ gửi nguyên cho AI")
    for oid, o in doc.get("data_objects", {}).items():
        if known_columns(doc, adapters, o["module_instance_id"]) is None:
            add("K13", f"{oid}: chưa có bản khai của phần mềm nguồn để đối chiếu bảng {o['table']}")
    # K19b: nút mà vai trò không bấm được
    for rid, role in doc["roles"].items():
        write, denied = set(), set()
        for sa in role.get("system_access", {}).values():
            write |= {m for m, v in sa["module_access"].items() if v == "write"}
            denied |= {t for t, v in sa.get("tools", {}).items() if v == "deny"}
        for vid, item in role.get("menu", {}).items():
            view = doc["views"][vid]
            for k, m in view.get("methods", {}).items():
                t = m["run"].get("tool")
                if t and k not in item.get("hide_methods", []) and (t in denied or m.get("module_instance_id", view["module_instance_id"]) not in write):
                    add("K19b", f"{role['label']}: không có quyền gọi {t} nên nút “{m['label']}” ở {view['label']} sẽ ẩn")
    # K21: phần mềm nguồn có đáp ứng được không
    master, untested = {}, {}
    for mid, mi in MI.items():
        for kind, feed in mi.get("data", {}).items():
            sid, ad, _ = source_of(doc, adapters, mid, kind)
            if feed.get("master"):
                master.setdefault(kind, ad)
            if not ad:
                add("K21", f"{SYS[sid]['name']}: chưa có bản khai adapter cho phần mềm này")
                continue
            ent = ad["entities"].get(kind, {"read": "none", "evidence": "unknown"})
            label = EN.get(kind, {}).get("label", kind)
            if ent["read"] == "none":
                add("K21", f"{mi['code']}: {ad['name']} chưa đọc được {label}")
            elif feed["mode"] == "live" and ent["read"] != "live":
                add("K21", f"{mi['code']}: {ad['name']} chỉ đồng bộ được {label}, không hỏi trực tiếp được")
            elif {ent["evidence"], ent.get("fields_evidence", ent["evidence"])} != {"tested"}:
                untested.setdefault((mi["code"], ad["name"], ent.get("fields_evidence", ent["evidence"])), []).append(label)
    for (code, soft, level), labels in untested.items():
        add("K21", f"{code}: {', '.join(labels)} từ {soft} mới ở mức {level}, chưa thử thật")
    for vid, view in doc.get("views", {}).items():
        for m in view.get("methods", {}).values():
            w = T.get(m["run"].get("tool"), {}).get("writes")
            ad = master.get(w["entity"]) if w else None
            if ad and w["op"] not in ad["entities"].get(w["entity"], {}).get("write", []):
                add("K21", f"{view['label']}: {ad['name']} không cho ghi {EN[w['entity']]['label']}, nút “{m['label']}” sẽ ẩn")
    called = {(s["tool"], s["module_instance_id"]) for w in doc.get("workflows", {}).values() for s in w["steps"].values() if s["type"] == "tool"}
    called |= {(f["tool"], f["module_instance_id"]) for r in doc.get("rules", {}).values() for f in r.get("facts", {}).values()}
    called |= {(s["tool"], s.get("module_instance_id", v["module_instance_id"])) for v in doc.get("views", {}).values() for b in v["blocks"].values() for _, s in block_sources(b)}
    for t, m in sorted(called):
        for e in [*T[t].get("reads", []), *([T[t]["writes"]["entity"]] if "writes" in T[t] else [])]:
            if not feed_of(doc, m, e):
                add("K21", f"{t} cần {EN.get(e, {}).get('label', e)} mà chưa phân hệ nào khai lấy ở đâu")
        loose = {}
        for f, o in T[t]["output"].items():
            _, ad, where = source_of(doc, adapters, m, o["entity"], o["field"]) if "entity" in o else (None, None, None)
            if ad and not where:
                loose.setdefault(ad["name"], []).append(f)
        for soft, fields in loose.items():
            add("K20", f"{t}: {', '.join(fields)} chưa nối tới trường nào của {soft}, nên bị giữ lại nếu AI gọi tool này")
    return out


OPS = {"eq": lambda a, b: a == b, "ne": lambda a, b: a != b, "gt": lambda a, b: a > b, "gte": lambda a, b: a >= b,
       "lt": lambda a, b: a < b, "lte": lambda a, b: a <= b, "in": lambda a, b: a in b}


def run_tests(doc):
    """K25: chạy từng kịch bản mẫu bằng bộ thông dịch tối giản, trả lời báo khi khác kết quả mong đợi."""
    out = []
    defaults = {k: p["default"] for k, p in doc.get("params", {}).items()}

    def ref(x, ctx):
        if not (isinstance(x, str) and x.startswith("$")):
            return x
        for k in x[1:].split("."):
            ctx = ctx[k]
        return ctx

    def ask(rule, given, facts, params):
        ctx = {"input": given, "facts": facts, "params": params}
        seen = {**given, **facts}
        for name, c in rule.get("calc", {}).items():
            op, args = next(iter(c.items()))
            total, *rest = [seen[a] if isinstance(a, str) and a[0] != "$" else ref(a, ctx) for a in args]
            for a in rest:
                total = total + a if op == "add" else total - a if op == "subtract" else total * a
            seen[name] = total
        hit = lambda when: all(OPS[o](seen[n], [ref(y, ctx) for y in v] if o == "in" else ref(v, ctx))
                               for n, cond in when.items() for o, v in cond.items())
        if rule["kind"] == "hard":
            return {"triggered": hit(rule["when"])}
        then = next(r["then"] for r in rule["rows"] if hit(r["when"]))
        values = {k: ref(v, ctx) for k, v in then.get("values", {}).items()}
        return {**values, "values": values, "action": then["action"], "levels": [[a["role_id"] for a in lv] for lv in then.get("levels", [])]}

    def walk(wf, t, params):
        ctx, went = {"start": t["input"], "params": params}, []

        def run(n, stop=None):
            while n not in wf["ends"] and n != stop:
                step, ans = wf["steps"][n], t["answers"].get(n, {})
                went.append(n)
                if step["type"] == "parallel":
                    for b in step["branches"]:
                        end = run(b, step["join"])
                        if end != step["join"]:
                            return end
                    n = step["join"]
                    continue
                data = ans.get("data", {})
                given = {k: ref(v, ctx) for k, v in step.get("with", {}).items()} if "for_each" not in step else {}
                if step["type"] == "rule":
                    data = ask(doc["rules"][step["rule_id"]], given, t.get("facts", {}).get(step["rule_id"], {}), params)
                    # Không tìm được cấp duyệt nào thì vào ngoại lệ, không tự duyệt.
                ctx[n] = data
                if "on_blocked" in step and ans.get("outcome") == "blocked":
                    n = step["on_blocked"]
                elif "on" in step:
                    n = step["on"][ans["outcome"]]
                elif isinstance(step["next"], str):
                    n = step["next"]
                else:
                    v = data[step["next"]["field"]]
                    v = str(v).lower() if isinstance(v, bool) else str(v)
                    n = step["next"]["cases"].get(v, step["next"]["default"])
            return n

        return run(wf["first"]), went

    for tid, t in doc.get("tests", {}).items():
        params, want = {**defaults, **t.get("params", {})}, t["expect"]
        try:
            if "rule_id" in t:
                got = ask(doc["rules"][t["rule_id"]], t["input"], t.get("facts", {}), params)
                diff = {k: got.get(k) for k in want if got.get(k) != want[k]}
            else:
                end, went = walk(doc["workflows"][t["workflow_id"]], t, params)
                diff = {} if end == want["end"] else {"end": end}
                diff.update({s: "không đi qua" for s in want.get("visits", []) if s not in went})
                diff.update({s: "lại đi qua" for s in want.get("skips", []) if s in went})
        except (KeyError, TypeError) as e:
            diff = {"thiếu dữ liệu hoặc nhánh": str(e)}
        if diff:
            out.append(f"{tid}: ra {diff}")
    return out


def patched(doc, path, value):
    """Bản sao của doc với value đặt vào path. value None là bỏ đi; {"$null": true} là ghi null."""
    doc = copy.deepcopy(doc)
    node = doc
    for k in path[:-1]:
        node = node.setdefault(k, {}) if isinstance(node, dict) else node[k]
    if value is None:
        del node[path[-1]]
    else:
        node[path[-1]] = None if value == {"$null": True} else value
    return doc


def check_module(m):
    """Lỗi bên trong một gói phân hệ và giữa các gói."""
    out, cat = [], load_modules()
    out += [f"loại dữ liệu {x} định nghĩa ở hai gói" for x in cat["dup"]]
    for name, t in m.get("tools", {}).items():
        used = {(o["entity"], o["field"]) for o in t["output"].values() if "entity" in o}
        out += [f"{name}: không có {e}.{f}" for e, f in used if f not in cat["entities"].get(e, {}).get("fields", {})]
        out += [f"{name}: không có loại dữ liệu {e}" for e in [*t.get("reads", []), *([t["writes"]["entity"]] if "writes" in t else [])] if e not in cat["entities"]]
        if t["risk"] == "read":
            out += [f"{name}: trả {e} mà reads không ghi" for e in {e for e, _ in used} - set(t["reads"])]
        if "undo" in t and cat["tools"].get(t["undo"], {}).get("risk", "read") == "read":
            out.append(f"{name}: tool hoàn tác {t['undo']} không có hoặc không phải tool ghi")
    return out


def main():
    bad = 0

    def report(ok, name, detail=""):
        nonlocal bad
        bad += not ok
        print(("đạt  " if ok else "HỎNG ") + name + (f"  → {detail}" if detail else ""))

    schemas = {p: load(p) for p in sorted(ROOT.glob("**/*.schema.json"))}
    registry = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas.values())
    V = {}
    for p, s in schemas.items():
        jsonschema.Draft202012Validator.check_schema(s)
        V[p.name.split(".")[0]] = jsonschema.Draft202012Validator(s, registry=registry)
    shape = lambda kind, doc: [("schema", f"{x.json_path}: {x.message[:140]}") for x in V[kind].iter_errors(doc)]
    cat, adapters = load_modules(), load_adapters()
    problems = lambda doc: shape("blueprint", doc) or semantic(doc, cat, adapters) or [("K25", x) for x in run_tests(doc)]
    say = lambda got: "; ".join(f"{c} {m}" for c, m in got[:6])

    if len(sys.argv) > 1:
        for f in sys.argv[1:]:
            doc = load(pathlib.Path(f))
            got = problems(doc)
            report(not got, f, "\n      ".join(["", *(f"{c} {m}" for c, m in got)]))
            for c, m in [] if got else notices(doc, cat, adapters):
                print(f"{c:5} {m}")
        sys.exit(bool(bad))

    report(True, "schema " + ", ".join(sorted(V)))
    for p in sorted((ROOT / "module" / "v1" / "modules").glob("*.json")):
        m = load(p)
        got = shape("module", m) or [("gói", x) for x in check_module(m)]
        report(not got, f"gói phân hệ {p.name}", say(got))
    for p in sorted((ROOT / "adapter" / "v1" / "adapters").glob("*.json")):
        a = load(p)
        got = shape("adapter", a) or [("tên", f"{e}.{f} không có trong gói phân hệ nào") for e, x in a["entities"].items()
                                      for f in ["", *x.get("fields", {})] if e not in cat["entities"] or f and f not in cat["entities"][e]["fields"]]
        report(not got, f"adapter {p.name}", say(got))
    examples = {n: load(V1 / "examples" / n) for n in ("minh-phat.json", "cua-hang-nho.json")}
    for name, doc in examples.items():
        got = problems(doc)
        report(not got, f"ví dụ {name}, {len(doc.get('tests', {}))} kịch bản mẫu", say(got))
    base = examples["minh-phat.json"]
    for c in load(V1 / "examples" / "valid-cases.json")["cases"]:
        doc = base
        for path, value in c["set"]:
            doc = patched(doc, path, value)
        got = problems(doc)
        report(not got, f"phải cho qua: {c['name']}", say(got))
    for c in load(V1 / "examples" / "invalid-cases.json")["cases"]:
        doc = base
        for path, value in c["set"]:
            doc = patched(doc, path, value)
        codes = {x[0] for x in problems(doc)}
        report(c["expect"] in codes, f"phải chặn: {c['name']} ({c['expect']})", "" if c["expect"] in codes else f"ra {codes or 'không lỗi'}")
    for c in load(V1 / "examples" / "notice-cases.json")["cases"]:
        doc = base
        for path, value in c["set"]:
            doc = patched(doc, path, value)
        got = problems(doc)
        hit = [m for k, m in notices(doc, cat, adapters) if k == c["expect"] and c["contains"] in m] if not got else []
        report(len(hit) == c.get("count", 1), f"phải báo: {c['name']} ({c['expect']})", say(got) if got else "" if len(hit) == c.get("count", 1) else f"ra {len(hit)} cảnh báo: {hit}")
    for p in sorted((ROOT / "eval" / "v1" / "examples").glob("*.json")):
        e = load(p)
        got = shape("eval", e) or check_eval(e, examples[e["blueprint"]], cat)
        report(not got, f"bộ câu hỏi {p.name}, {len(e['questions'])} câu", say(got))
    for name, doc in examples.items():
        for c, m in notices(doc, cat, adapters):
            print(f"{c:5} {name}: {m}")
    print("\nKết quả:", "tất cả đạt" if not bad else f"{bad} mục hỏng")
    sys.exit(bool(bad))


def check_eval(e, doc, cat):
    """Câu hỏi trỏ tới vai trò, tool, luồng có thật và tool nằm trong quyền của vai trò."""
    out = []
    for qid, q in e["questions"].items():
        want = q["expect"]
        for t in [*q.get("tool_data", {}), *(c["tool"] for c in want.get("calls", [])), *want.get("never_calls", [])]:
            if t not in cat["tools"]:
                out.append(("K01", f"{qid}: không có tool {t}"))
        for c in want.get("calls", []):
            out += [("K03", f"{qid}: {c['tool']} không nhận tham số {k}") for k in c.get("with", {}) if k not in cat["tools"].get(c["tool"], {}).get("input", {})]
        if q["role_id"] not in doc["roles"] or want.get("proposes_workflow_id", None) not in {None, *doc.get("workflows", {})}:
            out.append(("K01", f"{qid}: vai trò hoặc luồng không có trong {e['blueprint']}"))
    return out


if __name__ == "__main__":
    main()
