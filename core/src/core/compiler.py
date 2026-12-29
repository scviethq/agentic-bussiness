"""Biên dịch: bản thiết kế đã qua mọi kiểm tra thành `Program`, thứ duy nhất bộ máy đọc."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from blueprint import content_hash

from .catalog import Catalog
from .checks import Finding, check
from .checks.common import ruled_tools


class CompileError(Exception):
    def __init__(self, findings: list[Finding]):
        self.findings = findings
        super().__init__("; ".join(f"{f.code} {f.message}" for f in findings))


@dataclass(frozen=True)
class Program:
    doc: dict
    catalog: Catalog
    content_hash: str
    rules: dict[str, dict]
    workflows: dict[str, dict]
    roles: dict[str, dict]
    params: dict[str, Any]  # giá trị mặc định trong bản phát hành
    ruled_tools: frozenset[str]  # tool ghi chỉ được gọi từ trong luồng


def compile_blueprint(doc: dict, catalog: Catalog, *, accepted: bool = False) -> Program:
    """`accepted`: bản chạy đã nhận bản này rồi thì không kiểm lại. Bộ kiểm tra của phần mềm mới hơn có thể chặt hơn, mà
    doanh nghiệp đang chạy bằng nó không được đứng lại vì thế."""
    if not accepted and (errors := [f for f in check(doc, catalog) if f.blocking]):
        raise CompileError(errors)
    return Program(
        doc=doc,
        catalog=catalog,
        content_hash=content_hash(doc),
        rules=doc.get("rules", {}),
        workflows=doc.get("workflows", {}),
        roles=doc["roles"],
        params={k: p["default"] for k, p in doc.get("params", {}).items()},
        ruled_tools=frozenset(ruled_tools(doc, catalog.tools)),
    )
