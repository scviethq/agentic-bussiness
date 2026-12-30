"""Quy tắc động và quy tắc cứng."""

from __future__ import annotations

from ..params import minutes
from .common import Checker, as_list, feed_of, source_of, strings


def rules(ck: Checker) -> None:
    """K01, K03, K04, K28 và phần thay thế của K24."""
    doc = ck.doc
    T = ck.catalog.tools
    MI = doc["module_instances"]
    PARAMS = doc.get("params", {})
    RULES = doc.get("rules", {})
    add = ck.add
    tool_at = ck.tool_at
    inputs = ck.inputs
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


def file_ages(ck: Checker) -> None:
    """K28, chỉ nhắc: số liệu nạp từ file chỉ mới tới lần nạp gần nhất, không tự đồng bộ lại được."""
    doc, A = ck.doc, ck.catalog.adapters
    for rid, rule in doc.get("rules", {}).items():
        for name, f in rule.get("facts", {}).items():
            for e in ck.catalog.tools[f["tool"]].get("reads", []):
                feed, (sid, adapter, _) = feed_of(doc, f["module_instance_id"], e) or {}, source_of(doc, A, f["module_instance_id"], e)
                if adapter and adapter["transport"] == "file" and "max_age" in f and "every" in feed and minutes(f["max_age"]) < minutes(feed["every"]):
                    ck.add("K28", f"{rid}.facts.{name}: số chỉ được cũ {f['max_age']} mà file ở {doc['systems'][sid]['name']} nạp mỗi {feed['every']}, "
                                  "nên phần lớn thời gian quy tắc sẽ chặn")


def overlaps(ck: Checker) -> None:
    """K24: hai quy tắc cùng trả lời một câu hỏi, cùng chỗ, cùng mức cụ thể."""
    doc = ck.doc
    RULES = doc.get("rules", {})
    add = ck.add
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
