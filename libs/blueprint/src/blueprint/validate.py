"""Kiểm hình dạng bản thiết kế theo schema của chính phiên bản ghi trong tài liệu."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from functools import cache

from jsonschema import Draft202012Validator

from .schemas import READABLE_VERSIONS, load_schema


@dataclass(frozen=True)
class Problem:
    path: str
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


@cache
def _validator(version: str) -> Draft202012Validator:
    return Draft202012Validator(load_schema(version))


def _path(error) -> str:
    return ".".join(str(p) for p in error.absolute_path)


def validate(doc: dict) -> list[Problem]:
    if not isinstance(doc, dict):
        return [Problem("", "Bản thiết kế phải là một đối tượng JSON")]
    version = doc.get("schema_version")
    if version not in READABLE_VERSIONS:
        return [Problem("schema_version", f"Phiên bản schema {version} không đọc được; đọc được: {', '.join(READABLE_VERSIONS)}")]
    errors = sorted(_validator(version).iter_errors(doc), key=lambda e: (list(map(str, e.absolute_path)), e.message))
    return [Problem(_path(e), e.message) for e in errors]


def canonical_json(payload: dict) -> bytes:
    """Dạng JSON chuẩn dùng chung cho mã băm và chữ ký."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def content_hash(doc: dict) -> str:
    return hashlib.sha256(canonical_json(doc)).hexdigest()
