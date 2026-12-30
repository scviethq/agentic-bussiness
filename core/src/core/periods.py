"""Kỳ đặt tên sẵn trong bộ lọc của màn hình. Bản chạy và Studio (xem trước) dùng chung."""

from __future__ import annotations

from datetime import date, timedelta


def month_start(d: date, months: int = 0) -> date:
    n = d.year * 12 + d.month - 1 + months
    return date(n // 12, n % 12 + 1, 1)


def period(name: str, today: date) -> list[str] | None:
    """Tính cả hai đầu. Tuần bắt đầu từ thứ Hai."""
    monday, quarter = today - timedelta(days=today.weekday()), month_start(today, -((today.month - 1) % 3))
    day = timedelta(days=1)
    found = {
        "today": (today, today), "yesterday": (today - day, today - day),
        "this_week": (monday, monday + 6 * day), "last_week": (monday - 7 * day, monday - day), "next_week": (monday + 7 * day, monday + 13 * day),
        "this_month": (month_start(today), month_start(today, 1) - day), "last_month": (month_start(today, -1), month_start(today) - day),
        "this_quarter": (quarter, month_start(quarter, 3) - day), "last_quarter": (month_start(quarter, -3), quarter - day),
        "this_year": (date(today.year, 1, 1), date(today.year, 12, 31)),
    }.get(name)
    return [d.isoformat() for d in found] if found else None


def opening(f: dict, today: date):
    """Giá trị của một bộ lọc lúc mở màn hình."""
    given, kind = f.get("default"), f["type"]
    if kind == "date_range":
        return period(str(given), today) or period("this_month", today)
    if kind == "date":
        return today.isoformat() if given in (None, "today") else given
    if kind == "month":
        return month_start(today).isoformat() if given in (None, "this_month") else given
    return given
