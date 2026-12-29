"""Giao diện tới một phần mềm nguồn. Adapter dịch tên chuẩn của gói phân hệ sang bảng và trường của phần mềm đó."""

from __future__ import annotations

from typing import Protocol


class SourceDown(Exception):
    """Không nối được. Chắc chắn nguồn chưa ghi gì, nên thử lại được."""


class ResultUnknown(Exception):
    """Đã gửi lệnh mà không biết nguồn ghi chưa. Phải tìm lại theo khóa trước khi gửi lần nữa."""


class Adapter(Protocol):
    can_find_by_key: bool  # nguồn có cho tìm lại chứng từ theo khóa chống trùng không

    def read(self, entity: str, **where) -> list[dict]:
        """Các dòng có trường bằng giá trị đã cho. Điều kiện None thì bỏ qua."""

    def write(self, entity: str, op: str, data: dict, *, key: str, by: str | None) -> dict:
        """op: create, update, cancel. Ghi `key` vào chứng từ. `by` là người đứng tên, None là hệ thống. Trả bản ghi."""

    def find_by_key(self, entity: str, key: str) -> dict | None:
        """Chứng từ đã tạo với khóa này, đúng như `write` đã trả."""
