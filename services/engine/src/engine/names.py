"""Nạp trước tên khách và nhân viên vào từ điển, để che được cả những người AI chưa từng đọc tới."""

from __future__ import annotations

import time
from collections.abc import Mapping

from adapters import Adapter
from core.compiler import Program

from .privacy import Dictionary, Veil, _plan

FRESH = 6 * 3600.0


class Names:
    """Nhớ trong tiến trình đã nạp danh sách nào, lúc nào."""

    def __init__(self) -> None:
        self.at: dict[tuple[str, str, str], float] = {}

    def load(self, program: Program, sources: Mapping[str, Adapter], words: Dictionary) -> None:
        """Nguồn đang nối mà không đọc được thì lỗi cứ ném ra: chưa biết tên ai thì chưa gửi câu nào của người dùng đi."""
        for entity, spec in program.catalog.entities.items():
            if not spec.get("shared"):
                continue
            for mid, m in program.doc["module_instances"].items():
                if entity not in m.get("data", {}) or not _plan(program, mid, entity):
                    continue
                system = m["data"][entity].get("system_id", m["system_id"])
                if system not in sources or time.monotonic() - self.at.get((words.world, system, entity), -FRESH) < FRESH:
                    continue
                Veil(words, "names").rows(program, mid, entity, sources[system].read(entity))
                self.at[words.world, system, entity] = time.monotonic()
