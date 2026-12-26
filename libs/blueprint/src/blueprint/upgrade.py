"""Nâng bản nháp từng bước giữa các phiên bản schema. Bản phát hành không bao giờ nâng."""

from __future__ import annotations

import copy
from collections.abc import Callable

from .schemas import CURRENT_VERSION, READABLE_VERSIONS


class CannotUpgrade(ValueError):
    pass


def _1_2_to_1_3(doc: dict) -> dict:
    # Mọi phần mới của 1.3 đều tùy chọn, nên chỉ đổi số phiên bản.
    doc["schema_version"] = "1.3"
    return doc


STEPS: dict[tuple[str, str], Callable[[dict], dict]] = {
    ("1.2", "1.3"): _1_2_to_1_3,
}


def upgrade(doc: dict, to: str = CURRENT_VERSION) -> dict:
    """Bản sao của `doc` đã nâng tới `to`. Không sửa bản gốc."""
    start = doc.get("schema_version")
    if start not in READABLE_VERSIONS or to not in READABLE_VERSIONS:
        raise CannotUpgrade(f"Không có đường nâng từ {start!r} lên {to!r}")
    if READABLE_VERSIONS.index(to) < READABLE_VERSIONS.index(start):
        raise CannotUpgrade(f"Không hạ phiên bản từ {start} xuống {to}")
    out = copy.deepcopy(doc)
    current = start
    while current != to:
        nxt = READABLE_VERSIONS[READABLE_VERSIONS.index(current) + 1]
        step = STEPS.get((current, nxt))
        if step is None:
            raise CannotUpgrade(f"Thiếu bước nâng {current} lên {nxt}")
        out = step(out)
        current = nxt
    return out
