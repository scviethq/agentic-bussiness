"""Bản phát hành đang giữ trong CSDL, đã biên dịch.

Đọc thẳng `design.release`, không chép quy tắc hay luồng ra bảng khác. Mỗi lần hỏi bản mới nhất chỉ tốn một câu tìm số
lớn nhất, nên bản mới có hiệu lực ngay mà không phải khởi động lại.
"""

from __future__ import annotations

from dataclasses import dataclass
from weakref import WeakKeyDictionary

import sqlalchemy as sa
from core.catalog import load_catalog
from core.compiler import Program, compile_blueprint


class NoRelease(Exception):
    pass


@dataclass(frozen=True)
class Release:
    seq: int
    program: Program


_compiled: WeakKeyDictionary[sa.Engine, dict[int, Release]] = WeakKeyDictionary()


def current(engine: sa.Engine) -> Release:
    with engine.connect() as c:
        seq = c.execute(sa.text("SELECT max(seq) FROM design.release")).scalar_one()
    if seq is None:
        raise NoRelease("Bản chạy chưa nhận bản phát hành nào")
    return at(engine, seq)


def at(engine: sa.Engine, seq: int) -> Release:
    """Bản phát hành số `seq`. Một số đã nhận thì nội dung không bao giờ đổi, nên giữ lại dùng tiếp."""
    kept = _compiled.setdefault(engine, {})
    if seq not in kept:
        with engine.connect() as c:
            doc = c.execute(sa.text("SELECT payload -> 'blueprint' FROM design.release WHERE seq = :s"), {"s": seq}).scalar_one()
        kept[seq] = Release(seq, compile_blueprint(doc, load_catalog(), accepted=True))
    return kept[seq]
