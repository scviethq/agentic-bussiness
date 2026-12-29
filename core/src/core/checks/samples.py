"""K25: chạy từng kịch bản mẫu."""

from .common import OPS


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
