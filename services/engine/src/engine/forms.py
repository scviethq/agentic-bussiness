"""Kiểm dữ liệu người dùng gửi lên theo đúng các ô đã khai trong bản thiết kế."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime

NUMBER = (int, float)


def _is_date(v: object) -> bool:
    try:
        return isinstance(v, str) and bool(date.fromisoformat(v))
    except ValueError:
        return False


def _is_moment(v: object) -> bool:
    try:
        return isinstance(v, str) and bool(datetime.fromisoformat(v))
    except ValueError:
        return False


def _number(v: object) -> bool:
    return isinstance(v, NUMBER) and not isinstance(v, bool)


KINDS: dict[str, tuple[Callable[[object], bool], str]] = {
    "string": (lambda v: isinstance(v, str), "phải là chữ"),
    "number": (_number, "phải là số"),
    "money": (lambda v: isinstance(v, int) and not isinstance(v, bool), "phải là số tiền nguyên đồng"),
    "percent": (lambda v: _number(v) and 0 <= v <= 100, "phải là số từ 0 đến 100"),
    "boolean": (lambda v: isinstance(v, bool), "phải là có hoặc không"),
    "date": (_is_date, "phải là ngày dạng năm-tháng-ngày"),
    "datetime": (_is_moment, "phải là ngày và giờ"),
    "list": (lambda v: isinstance(v, list) and len(v) > 0, "phải có ít nhất một dòng"),
    "object": (lambda v: isinstance(v, dict), "phải là một bản ghi"),
}


def problem(fields: dict, data: dict) -> str | None:
    """Câu báo lỗi đầu tiên, hoặc None khi dữ liệu dùng được."""
    for name in data:
        if name not in fields:
            return f"Không có ô {name}"
    for name, spec in fields.items():
        value, label = data.get(name), spec.get("label", name)
        if value is None or value == "":
            if spec.get("required"):
                return f"Chưa nhập {label}"
            continue
        good, said = KINDS[spec["type"]]
        if not good(value):
            return f"{label} {said}"
    return None
