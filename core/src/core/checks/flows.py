"""Luồng: sơ đồ, dữ liệu qua từng bước, ai đứng tên, dữ liệu agent đọc."""

from __future__ import annotations

import re

from .common import Checker, DEAD_EDGES, edges, strings, workflow_writes


def _reach(steps, n, stop, acc):
    if n in steps and n != stop and n not in acc:
        acc.add(n)
        for _, t in edges(steps[n]):
            _reach(steps, t, stop, acc)
    return acc


def _available(steps: dict, first: str, order: list[str]) -> dict[str, set[str]]:
    """Tới mỗi bước thì những bước nào chắc chắn đã xong và có dữ liệu. `order`: các bước theo thứ tự đi."""
    have, joins = {first: set()}, {s["join"]: s["branches"] for s in steps.values() if s["type"] == "parallel"}
    for n in order:
        incoming = {p: have[p] | ({p} if not {e for e, t in edges(steps[p]) if t == n} & DEAD_EDGES else set())
                    for p in order if p in have and any(t == n for _, t in edges(steps[p]))}
        if n in joins:  # điểm gộp: mọi nhánh đều đã xong
            groups = [[v for p, v in incoming.items() if p in _reach(steps, b, n, set())] for b in joins[n]]
            have[n] = set().union(*(set.intersection(*g) for g in groups if g))
        elif incoming:
            have[n] = set.intersection(*incoming.values())
    return have


def available(flow: dict) -> dict[str, set[str]]:
    """Như trên, cho trang vẽ luồng. Sơ đồ có vòng hoặc nối vào chỗ trống thì chưa trả lời được: trả rỗng."""
    steps, state, order = flow["steps"], {}, []

    def walk(n: str) -> bool:
        if n in flow["ends"] or state.get(n) == 2:
            return True
        if n not in steps or state.get(n) == 1:
            return False
        state[n] = 1
        if not all([walk(t) for _, t in edges(steps[n])] + ([walk(steps[n]["join"])] if "join" in steps[n] else [])):
            return False
        state[n] = 2
        order.insert(0, n)
        return True

    return _available(steps, flow["first"], order) if walk(flow["first"]) else {}


def flows(ck: Checker) -> None:
    """K01, K02, K03, K17, K19."""
    doc = ck.doc
    T = ck.catalog.tools
    EV = ck.catalog.events
    RULES = doc.get("rules", {})
    WFS = doc.get("workflows", {})
    VIEWS = doc.get("views", {})
    ROLES = doc.get("roles", {})
    add = ck.add
    tool_at = ck.tool_at
    inputs = ck.inputs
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
        if any(m.startswith((f"{wid}: quay vòng", f"{wid}: không có bước")) for _, m in ck.found):
            continue  # sơ đồ hỏng thì chưa xét được dữ liệu

        have = _available(steps, first, order)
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

        def may_be_empty(ref):
            """Ô người dùng được phép để trống: lúc bắt đầu, hoặc ở một bước giao việc."""
            root, _, name = ref[1:].partition(".") if isinstance(ref, str) and ref.startswith("$") else ("", "", "")
            box = start.get("manual", {}).get("input", {}) if root == "start" else (
                steps[root].get("output", {}) if root in steps and steps[root]["type"] == "human_task" else {})
            return name in box and not box[name].get("required")

        def check_filled(where, refs):
            for k, ref in refs.items():
                if may_be_empty(ref):
                    add("K03", f"{where}: {k} phải có giá trị mà ô {ref} được để trống; ghi required cho ô đó")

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
                check_filled(where, {"for_each": s["for_each"]})
            if isinstance(s.get("next"), dict) and s["next"]["field"] not in fields(n):
                add("K03", f"{where}: rẽ nhánh theo {s['next']['field']} mà bước này không trả")
            wants, given = None, s.get("with", {})
            if s["type"] == "tool":
                tool = tool_at(where, s["tool"], s["module_instance_id"])
                wants = tool and tool["input"]
                undo = s.get("undo")
                if isinstance(undo, str) and undo not in T:
                    add("K01", f"{where}: không có tool hoàn tác {undo}")
                elif isinstance(undo, str) and tool:
                    for k, v in T[undo]["input"].items():
                        if v.get("required") and k not in tool["output"] and k not in given:
                            add("K03", f"{where}: tool hoàn tác {undo} cần {k} mà bước này không trả, cũng không gửi")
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
                check_filled(where, s["match"])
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
                check_filled(where, {k: v for k, v in given.items() if wants.get(k, {}).get("required")})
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
