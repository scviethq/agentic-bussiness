"""Đặt hai danh sách cạnh nhau rồi chỉ ra dòng lệch. Dùng cho khối so khớp và cho tool tính tiền chưa khớp."""

from __future__ import annotations

from typing import Any


def _same(value: Any) -> Any:
    return " ".join(value.split()).casefold() if isinstance(value, str) else value


def pair(left: list[dict], right: list[dict], match: list[tuple[str, str]], values: dict[str, tuple[str, str, float]] = {}) -> list[dict]:
    """Mỗi dòng: hai bên, và những số lệch nhau. Khóa trống thì không ghép với gì cả; nhiều dòng cùng khóa thì ghép lần lượt.
    Dòng chưa khớp xếp trước."""
    waiting: dict[tuple, list[dict]] = {}
    for r in right:
        waiting.setdefault(tuple(_same(r.get(k)) for _, k in match), []).append(r)
    out = []
    for x in left:
        key = tuple(_same(x.get(k)) for k, _ in match)
        found = waiting[key].pop(0) if all(v not in (None, "") for v in key) and waiting.get(key) else None
        off = [n for n, (a, b, near) in values.items() if not _near(x.get(a), found.get(b), near)] if found else []
        out.append({"left": x, "right": found, "off": off, "state": "left_only" if not found else "differs" if off else "same"})
    out += [{"left": None, "right": r, "off": [], "state": "right_only"} for rest in waiting.values() for r in rest]
    return sorted(out, key=lambda r: r["state"] == "same")


def _near(a: Any, b: Any, near: float) -> bool:
    numbers = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (a, b))
    return abs(a - b) <= near if numbers else _same(a) == _same(b)


def pair_block(show: dict, left: list[dict], right: list[dict]) -> list[dict]:
    """Theo phần `show` của khối so khớp trong bản thiết kế."""
    return pair(left, right, [(m["left"], m["right"]) for m in show["match"].values()],
                {k: (v["left"], v["right"], v.get("tolerance", 0)) for k, v in show["values"].items()})
