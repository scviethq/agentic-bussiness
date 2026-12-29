"""Tính hạn: `30m`, `4h`, `2d` theo đồng hồ; `4wh`, `2wd` theo giờ làm việc của doanh nghiệp."""

from __future__ import annotations

import re
from collections.abc import Collection
from datetime import date, datetime, time, timedelta, timezone

LOCAL = timezone(timedelta(hours=7), "Asia/Ho_Chi_Minh")  # Việt Nam không đổi giờ theo mùa, nên khỏi cần dữ liệu múi giờ
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def add_wait(start: datetime, wait: str, working_time: dict | None, holidays: Collection[date] = ()) -> datetime:
    """Thời điểm hết hạn, theo giờ Việt Nam. `start` phải có múi giờ."""
    number, unit = re.fullmatch(r"(\d+)(m|h|d|wh|wd)", wait).groups()
    n, now = int(number), start.astimezone(LOCAL)
    if unit in ("m", "h", "d"):
        return now + n * {"m": timedelta(minutes=1), "h": timedelta(hours=1), "d": timedelta(days=1)}[unit]
    if working_time is None:
        raise ValueError(f"Hạn {wait} tính theo giờ làm việc mà doanh nghiệp chưa khai giờ làm việc")
    opens, closes = time.fromisoformat(working_time["start"]), time.fromisoformat(working_time["end"])

    def works(day: date) -> bool:
        return DAYS[day.weekday()] in working_time["days"] and day not in holidays

    def at(day: date, moment: time) -> datetime:
        return datetime.combine(day, moment, LOCAL)

    def next_opening(day: date) -> datetime:
        day += timedelta(days=1)
        while not works(day):
            day += timedelta(days=1)
        return at(day, opens)

    # Đưa về một thời điểm trong giờ làm việc
    if not works(now.date()) or now >= at(now.date(), closes):
        now = next_opening(now.date())
    now = max(now, at(now.date(), opens))
    if unit == "wd":
        for _ in range(n):
            now = datetime.combine(next_opening(now.date()).date(), now.time(), LOCAL)
        return now
    left = timedelta(hours=n)
    while left > (today := at(now.date(), closes) - now):
        left -= today
        now = next_opening(now.date())
    return now + left
