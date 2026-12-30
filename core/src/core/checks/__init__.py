"""Bộ kiểm tra bản thiết kế, mã K01 đến K28. Danh sách mã ở thiet-ke-chi-tiet.md mục 5.4.

K06, K07, K09, K11, K14, K22 cần người dùng hoặc bản chạy thật nên không nằm ở đây.
"""

from __future__ import annotations

from dataclasses import dataclass

from blueprint import validate

from ..catalog import Catalog
from . import flows, notices, rules, structure, views
from .common import Checker
from ..simulate import run_tests

BLOCKING = (structure.references, structure.organization, structure.masters, rules.rules, rules.overlaps, structure.agents,
            flows.flows, views.views, views.role_access, structure.personal_data)


@dataclass(frozen=True)
class Finding:
    code: str
    message: str
    blocking: bool


def check(doc: dict, catalog: Catalog) -> list[Finding]:
    """Hình dạng trước, rồi nội dung, rồi kịch bản mẫu. Có lỗi phải chặn thì chưa xét cảnh báo."""
    if shape := validate(doc):
        return [Finding("schema", f"{p.path or '(gốc)'}: {p.message[:140]}", True) for p in shape]
    c = Checker(doc, catalog)
    for step in BLOCKING:
        step(c)
    if errors := c.found or [("K25", x) for x in run_tests(doc)]:
        return [Finding(code, message, True) for code, message in errors]
    c = Checker(doc, catalog)
    notices.notices(c)
    rules.file_ages(c)
    return [Finding(code, message, False) for code, message in c.found]
