"""So hai bản thiết kế, để người phát hành thấy mình sắp đổi gì ở bản đang chạy."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

IGNORED = {"$schema", "schema_version", "layout"}
SINGLE = {"business", "ai"}  # cả phần là một mục, không phải danh sách


@dataclass(frozen=True)
class Change:
    section: str
    name: str  # tên người đọc nhận ra; trống khi cả phần là một mục
    kind: Literal["added", "changed", "removed"]


def changes(old: dict, new: dict) -> list[Change]:
    """Mỗi mục đổi một dòng, theo thứ tự các phần trong bản mới. Vị trí hình vẽ không tính là đổi."""
    out = []
    for section in dict.fromkeys([*new, *old]):
        if section in IGNORED:
            continue
        if section in SINGLE:
            before, after = ({"": d[section]} if section in d else {} for d in (old, new))
        else:
            before, after = old.get(section, {}), new.get(section, {})
        for key in dict.fromkeys([*after, *before]):
            if key not in before:
                out.append(Change(section, _name(key, after[key]), "added"))
            elif key not in after:
                out.append(Change(section, _name(key, before[key]), "removed"))
            elif before[key] != after[key]:
                out.append(Change(section, _name(key, after[key]), "changed"))
    return out


def _name(key: str, item: object) -> str:
    if not key or not isinstance(item, dict):
        return key
    return item.get("name") or item.get("label") or item.get("message") or item.get("code") or key
