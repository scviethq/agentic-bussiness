"""Cảnh báo, không chặn: K08, K10, K12, K13 và K20 khi chưa đối chiếu được, K19b, K21, K27."""

from __future__ import annotations

from .common import Checker, block_sources, feed_of, known_columns, source_of


def notices(ck: Checker) -> None:
    """Mọi cảnh báo."""
    doc = ck.doc
    T = ck.catalog.tools
    EN = ck.catalog.entities
    adapters = ck.catalog.adapters
    MI = doc["module_instances"]
    SYS = doc["systems"]
    add = ck.add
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
                    use |= {(m, o["entity"]) for o in {**T[t]["output"], **T[t].get("rows", {})}.values() if "entity" in o}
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
                add("K21", f"“{T[t]['label']}” cần {EN.get(e, {}).get('label', e)} mà chưa phân hệ nào khai lấy ở đâu")
        loose = {}
        for f, o in {**T[t]["output"], **T[t].get("rows", {})}.items():
            _, ad, where = source_of(doc, adapters, m, o["entity"], o["field"]) if "entity" in o else (None, None, None)
            if ad and not where:
                loose.setdefault(ad["name"], []).append(f)
        for soft, fields in loose.items():
            add("K20", f"{t}: {', '.join(fields)} chưa nối tới trường nào của {soft}, nên bị giữ lại nếu AI gọi tool này")
