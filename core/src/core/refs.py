"""Đường dẫn `$goc.truong` trong bản thiết kế. Chỉ là đường dẫn, không phải biểu thức."""

from __future__ import annotations

from typing import Any


class MissingValue(Exception):
    """Một đường dẫn hay một số liệu không có giá trị để dùng."""

    def __init__(self, path: str):
        self.path = path
        super().__init__(f"Không có giá trị của {path}")


def resolve(node: Any, scope: dict) -> Any:
    """Bản sao của node với mọi chuỗi `$a.b` thay bằng giá trị trong scope."""
    if isinstance(node, dict):
        return {k: resolve(v, scope) for k, v in node.items()}
    if isinstance(node, list):
        return [resolve(v, scope) for v in node]
    if not (isinstance(node, str) and node.startswith("$")):
        return node
    value: Any = scope
    for key in node[1:].split("."):
        if not isinstance(value, dict) or key not in value:
            raise MissingValue(node)
        value = value[key]
    return value
