"""Lần quét cuối trước khi ra ngoài. Chỉ đếm và báo: trường BA không khai thì vẫn được gửi, nhưng phải có người biết."""

from __future__ import annotations

import re
from typing import Any

PATTERNS = {
    "phone": re.compile(r"(?<!\d)(?:0|\+?84)[ .-]?[35789](?:[ .-]?\d){8}(?!\d)"),
    "id_number": re.compile(r"(?<!\d)0\d{11}(?!\d)"),
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
}


def _strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict) and value.get("type") != "raw":  # nguyên văn của model, phần chữ đã có ở khối bên cạnh
        for k, v in value.items():
            if k not in ("signature", "data"):  # khối suy nghĩ đã mã hóa của model
                yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def look(value: Any) -> dict[str, int]:
    """Loại → số chỗ trông như dữ liệu cá nhân."""
    found: dict[str, int] = {}
    for text in _strings(value):
        for name, pattern in PATTERNS.items():
            if n := len(pattern.findall(text)):
                found[name] = found.get(name, 0) + n
    return found
