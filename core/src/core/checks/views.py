"""Màn hình, thao tác, quyền của vai trò trên màn hình."""

from __future__ import annotations

from .common import Checker, block_sources, ruled_tools, strings, target_inputs


def views(ck: Checker) -> None:
    """K01, K03, K18, K19, K26."""
    doc = ck.doc
    T = ck.catalog.tools
    VIEWS = doc.get("views", {})
    add = ck.add
    tool_at = ck.tool_at
    inputs = ck.inputs
    ruled = ruled_tools(doc, T)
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
                fields = outputs[bid, side] = tool.get("rows", tool["output"])
                inputs(where, src.get("with", {}), tool["input"])
                for _, s in strings(src.get("with", {})):
                    if s.startswith("$") and s.split(".")[0] != "$params" and (s.split(".")[0] != "$filters" or s[9:] not in filters):
                        add("K03", f"{where}: không có {s}")
                used = [show[f] for f in used_fields.get(b["kind"], ()) if f in show]
                used += list(show.get("columns", {})) + list(show.get("series", {})) + list(show.get("fields", {}))
                if b["kind"] == "compare":
                    used = [p[side] for p in [*show["match"].values(), *show["values"].values()]]
                for f in used:
                    if f not in fields:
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


def role_access(ck: Checker) -> None:
    """K01, K18, K19: quyền và màn hình của vai trò."""
    doc = ck.doc
    T = ck.catalog.tools
    MI = doc["module_instances"]
    SYS = doc["systems"]
    VIEWS = doc.get("views", {})
    ROLES = doc.get("roles", {})
    add = ck.add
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
            when = d.get("start", {}).get("schedule", {}).get("time", "")
            if when.startswith("$params.") and doc.get("params", {}).get(when.removeprefix("$params."), {}).get("type", "time") != "time":
                add("K01", f"{rid}.{did}: giờ của lịch phải là một tham số kiểu giờ")
            for mid in d["module_instance_ids"]:
                if role.get("system_access") and mid not in access:
                    add("K19", f"{rid}.{did}: làm việc ở {mid} mà không có quyền ở đó")
