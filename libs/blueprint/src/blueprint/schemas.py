"""Nạp schema bản thiết kế theo phiên bản.

Khi cài từ wheel, schema nằm trong gói (`blueprint/_schemas/v1`). Khi phát triển trong kho,
đọc thẳng `schemas/blueprint/v1` ở gốc kho.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

CURRENT_VERSION = "1.3"
READABLE_VERSIONS = ["1.2", "1.3"]


def _schema_dir() -> Path:
    packaged = Path(__file__).parent / "_schemas" / "v1"
    if packaged.is_dir():
        return packaged
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "schemas" / "blueprint" / "v1"
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("Không tìm thấy thư mục schema của bản thiết kế")


def load_example(name: str) -> dict:
    """Bản thiết kế mẫu, ví dụ "minh-phat"."""
    return json.loads((_schema_dir() / "examples" / f"{name}.json").read_text(encoding="utf-8"))


@cache
def load_schema(version: str) -> dict:
    """Schema của đúng một phiên bản. Phiên bản hiện hành nằm ở blueprint.schema.json."""
    if version not in READABLE_VERSIONS:
        raise KeyError(version)
    base = _schema_dir()
    path = base / "blueprint.schema.json" if version == CURRENT_VERSION else base / "versions" / f"{version}.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))
