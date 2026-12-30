"""Hình dạng chung của tool. Tool không biết mình đang nối với phần mềm nào."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

#: read(entity, **where) -> các dòng khớp. Một giá trị là bằng, danh sách là một trong số đó, cặp (từ, đến) là khoảng
#: ngày tính cả hai đầu. Điều kiện None thì bỏ qua.
Read = Callable[..., list[dict]]
LOCAL = timezone(timedelta(hours=7))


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


def now() -> datetime:
    return datetime.now(LOCAL)


def moment(text: str | None) -> datetime | None:
    """Mốc thời gian ở nguồn, tính theo giờ Việt Nam. Không đọc được thì None."""
    try:
        at = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return at.astimezone(LOCAL) if at.tzinfo else at.replace(tzinfo=LOCAL)


def day(text: str | None) -> date | None:
    at = moment(text)
    return at.date() if at else None


def period(args: dict, name: str = "period") -> tuple[str, str] | None:
    given = args.get(name)
    if given is None:
        return None
    if not isinstance(given, (list, tuple)) or len(given) != 2 or not all(day(d) for d in given):
        raise ToolRefused("Kỳ xem phải có ngày đầu và ngày cuối")
    return given[0], given[1]


def month(args: dict) -> tuple[date, date]:
    """Ngày đầu và ngày cuối của tháng được hỏi, không nói gì thì là tháng này."""
    at = day(args["month"]) if args.get("month") else now().date()
    if at is None:
        raise ToolRefused("Tháng không hợp lệ")
    first = at.replace(day=1)
    return first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def names(read: Read, ids: set[str]) -> dict[str, str]:
    """Mã khách → tên. Không nối được nơi giữ khách thì trả trống: thiếu tên vẫn hơn mất cả danh sách."""
    try:
        return {c["customer_id"]: c.get("name") for c in read("customer", customer_id=sorted(ids))} if ids else {}
    except ToolRefused:
        return {}
