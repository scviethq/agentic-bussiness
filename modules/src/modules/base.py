"""Hình dạng chung của tool. Tool không biết mình đang nối với phần mềm nào."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

#: read(entity, **where) -> các dòng khớp. Điều kiện None thì bỏ qua.
Read = Callable[..., list[dict]]


class ToolRefused(Exception):
    """Yêu cầu sai nên gọi lại cũng vô ích. Lời báo viết cho người dùng đọc."""


@dataclass(frozen=True)
class NoWrite:
    """Không ghi gì, và đây là câu trả lời. Ví dụ thiếu hàng."""

    answer: dict


@dataclass(frozen=True)
class WriteTool:
    """Tool ghi, tách hai phần. Khi nguồn đã ghi mà mất câu trả lời thì cổng tool chỉ gọi `result`, vì xét lại từ đầu
    sẽ sai: hàng vừa giữ xong thì tồn đã giảm."""

    prepare: Callable[[Read, dict], dict | NoWrite]  # kiểm tra, trả dữ liệu sẽ ghi
    result: Callable[[dict], dict]  # từ bản ghi ở nguồn ra kết quả của tool


ReadTool = Callable[[Read, dict], dict | list[dict]]


def matches(q: str | None, *texts: str | None) -> bool:
    """Tìm không phân biệt hoa thường. Không gõ gì là lấy hết."""
    return not q or any(q.casefold() in (t or "").casefold() for t in texts)
