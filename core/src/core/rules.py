"""Xét quy tắc động và quy tắc cứng. Số nào cũng tính bằng Decimal, không bằng số thực nhị phân."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from operator import eq, ge, gt, le, lt, ne
from typing import TYPE_CHECKING, Any

from .refs import MissingValue, resolve

if TYPE_CHECKING:
    from .compiler import Program

OPS = {"eq": eq, "ne": ne, "gt": gt, "gte": ge, "lt": lt, "lte": le, "in": lambda a, b: a in b}
CALC = {"add": lambda a, b: a + b, "subtract": lambda a, b: a - b, "multiply": lambda a, b: a * b}


class NoRule(Exception):
    """Không có quy tắc nào còn hiệu lực để hỏi."""


def _exact(x: Any) -> Any:
    if isinstance(x, list):
        return [_exact(v) for v in x]
    return Decimal(str(x)) if isinstance(x, (int, float)) and not isinstance(x, bool) else x


def _figures(rule: dict, given: dict, facts: dict, params: dict) -> tuple[dict, dict]:
    """(gốc cho đường dẫn `$`, số liệu theo tên cho điều kiện), kể cả kết quả của `calc`."""
    scope = {"input": given, "facts": facts, "params": params}
    named = {**given, **facts}
    for name, formula in rule.get("calc", {}).items():
        [(op, args)] = formula.items()
        total = None
        for arg in args:
            value = named.get(arg) if isinstance(arg, str) and not arg.startswith("$") else resolve(arg, scope)
            if value is None:
                raise MissingValue(str(arg))
            total = _exact(value) if total is None else CALC[op](total, _exact(value))
        named[name] = total
    return scope, named


def _hit(when: dict, scope: dict, named: dict) -> bool:
    for name, condition in when.items():
        if name not in named:
            raise MissingValue(name)
        for op, right in condition.items():
            if named[name] is None and op not in ("eq", "ne"):
                raise MissingValue(name)
            if not OPS[op](_exact(named[name]), _exact(resolve(right, scope))):
                return False
    return True


def decide(rule: dict, given: dict, facts: dict, params: dict) -> dict:
    """Dòng khớp đầu tiên của quy tắc động."""
    scope, named = _figures(rule, given, facts, params)
    for i, row in enumerate(rule["rows"]):
        if _hit(row["when"], scope, named):
            then = row["then"]
            values = resolve(then.get("values", {}), scope)
            return {**values, "values": values, "action": then["action"], "levels": then.get("levels", []), "row": i}
    raise NoRule("Quy tắc không có dòng nào khớp")  # K04 đã chặn: dòng cuối luôn là mặc định


def triggered(rule: dict, given: dict, facts: dict, params: dict) -> bool:
    """Quy tắc cứng có bị vi phạm không."""
    scope, named = _figures(rule, given, facts, params)
    return _hit(rule["when"], scope, named)


def ancestors(org_units: dict, org_unit_id: str) -> Iterator[str]:
    """Đơn vị này rồi các đơn vị cha, từ gần tới xa. Đơn vị đã bỏ ở bản phát hành mới thì coi như nằm ngay dưới gốc."""
    unit: str | None = org_unit_id
    if unit not in org_units:
        yield unit
        unit = next(u for u, x in org_units.items() if x["parent_id"] is None)
    while unit is not None:
        yield unit
        unit = org_units[unit]["parent_id"]


def _in_force(rule: dict, on: date) -> bool:
    return rule.get("effective_from", "0") <= on.isoformat() <= rule.get("effective_to", "9")


def _distance(program: Program, unit_ids: list[str], org_unit_id: str) -> int | None:
    """Đơn vị được ghi ở cách bao nhiêu bậc. None là không thuộc."""
    chain = list(ancestors(program.doc["org_units"], org_unit_id))
    return min((chain.index(u) for u in unit_ids if u in chain), default=None)


def pick_rule(program: Program, rule_id: str, *, org_unit_id: str, on: date) -> str:
    """Quy tắc động dùng cho đơn vị này: chính nó, hoặc quy tắc riêng thay cho nó. Cụ thể nhất thì thắng."""
    modules = program.doc["module_instances"]

    def rank(rid: str) -> tuple[int, int] | None:
        """Nhỏ hơn là cụ thể hơn. None là không áp dụng cho đơn vị này."""
        rule = program.rules[rid]
        if units := rule.get("org_unit_ids"):
            far = _distance(program, units, org_unit_id)
            return None if far is None else (0, far)
        if mids := rule.get("module_instance_ids"):
            serves = any(not (u := modules[m].get("org_unit_ids")) or _distance(program, u, org_unit_id) is not None for m in mids)
            return (1, 0) if serves else None
        return (2, 0)

    ranked = []
    for rid, rule in program.rules.items():
        if rid != rule_id and rule.get("replaces") != rule_id or not _in_force(rule, on):
            continue
        place = rank(rid)
        if place is None and rid == rule_id:
            place = (3, 0)  # luồng gọi đích danh quy tắc này, nên nó vẫn trả lời khi không có cái nào hợp hơn
        if place is not None:
            ranked.append((place, rid))
    if not ranked:
        raise NoRule(f"Quy tắc “{program.rules[rule_id]['name']}” không còn hiệu lực ngày {on:%d/%m/%Y}")
    return min(ranked)[1]


def hard_rules(program: Program, tool: str, module_instance_id: str, *, org_unit_id: str, on: date) -> list[str]:
    """Mọi quy tắc cứng phải chạy trước lệnh ghi này, xếp theo khóa."""
    out = []
    for rid, rule in sorted(program.rules.items()):
        names = rule.get("on_tool", [])
        if rule["kind"] != "hard" or tool not in ([names] if isinstance(names, str) else names) or not _in_force(rule, on):
            continue
        if rule.get("module_instance_ids") and module_instance_id not in rule["module_instance_ids"]:
            continue
        if rule.get("org_unit_ids") and _distance(program, rule["org_unit_ids"], org_unit_id) is None:
            continue
        out.append(rid)
    return out
