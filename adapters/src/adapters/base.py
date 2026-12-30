"""Giao diện tới một phần mềm nguồn. Adapter dịch tên chuẩn của gói phân hệ sang bảng và trường của phần mềm đó."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from typing import Any, Protocol

LOCAL = timezone(timedelta(hours=7))


class SourceDown(Exception):
    """Không nối được. Chắc chắn nguồn chưa ghi gì, nên thử lại được."""


class SourceRefused(Exception):
    """Nối được nhưng nguồn không trả số liệu. Câu này viết cho người dùng đọc, không chứa dữ liệu."""


class ResultUnknown(Exception):
    """Đã gửi lệnh mà không biết nguồn ghi chưa. Phải tìm lại theo khóa trước khi gửi lần nữa."""


class Adapter(Protocol):
    can_find_by_key: bool  # nguồn có cho tìm lại chứng từ theo khóa chống trùng không

    def read(self, entity: str, **where) -> list[dict]:
        """Các dòng khớp mọi điều kiện: một giá trị là bằng, danh sách là một trong số đó, cặp (từ, đến) là khoảng ngày
        tính cả hai đầu. Điều kiện None thì bỏ qua."""

    # Nguồn tự tìm theo chữ được thì có thêm `search(entity, keys, words, limit)`. Không có thì nơi gọi đọc hết rồi tự lọc.

    def refuses_to_write(self, entity: str, by: str | None = None) -> str | None:
        """Vì sao không ghi được loại dữ liệu này, dưới tên `by` nếu có. None là ghi được."""

    def write(self, entity: str, op: str, data: dict, *, key: str, by: str | None) -> dict:
        """op: create, update, cancel. Raise SourceDown hay SourceRefused thì chắc chắn chưa ghi gì; không chắc thì ResultUnknown. Ghi `key` vào chứng từ. `by` là người đứng tên, None là hệ thống. Trả bản ghi."""

    def find_by_key(self, entity: str, key: str) -> dict | None:
        """Chứng từ đã tạo với khóa này, đúng như `write` đã trả. Có `unfinished` là mới tạo dở, gọi `write` lần nữa để làm nốt."""


# ---- điều kiện đọc, cho nguồn không tự lọc được


def equals(where: dict) -> dict:
    """Phần điều kiện chỉ là bằng nhau."""
    return {k: v for k, v in where.items() if v is not None and not isinstance(v, (list, tuple))}


def narrow(rows: Iterable[dict], where: dict) -> list[dict]:
    """Lọc nốt theo danh sách và khoảng ngày."""
    rest = {k: v for k, v in where.items() if isinstance(v, (list, tuple))}
    return [r for r in rows if all(_fits(r.get(k), v) for k, v in rest.items())]


def _fits(value: Any, want: list | tuple) -> bool:
    if isinstance(want, list):
        return value in want
    day = day_of(value)
    return day is not None and (want[0] is None or day >= day_of(want[0])) and (want[1] is None or day <= day_of(want[1]))


def day_of(value: Any) -> date | None:
    """Ngày ở Việt Nam của một mốc thời gian. Không đọc được thì None."""
    if isinstance(value, datetime):
        return value.astimezone(LOCAL).date() if value.tzinfo else value.date()
    if isinstance(value, date) or value is None:
        return value
    try:
        return day_of(datetime.fromisoformat(value))
    except (TypeError, ValueError):
        return None
