from datetime import UTC, date, datetime

import pytest

from core.worktime import LOCAL, add_wait

WORK = {"days": ["mon", "tue", "wed", "thu", "fri", "sat"], "start": "08:00", "end": "17:00"}
at = lambda s: datetime.fromisoformat(s).replace(tzinfo=LOCAL)


@pytest.mark.parametrize("start, wait, end", [
    ("2026-12-26T16:30", "4wh", "2026-12-28T11:30"),  # thứ Bảy gần hết giờ: sang thứ Hai
    ("2026-12-26T16:30", "4h", "2026-12-26T20:30"),
    ("2026-12-26T16:30", "30m", "2026-12-26T17:00"),
    ("2026-12-25T10:00", "2wd", "2026-12-28T10:00"),
    ("2026-12-26T20:00", "2wd", "2026-12-30T08:00"),  # ngoài giờ: tính từ 08:00 thứ Hai
    ("2026-12-28T06:00", "1wh", "2026-12-28T09:00"),
    ("2026-12-28T13:00", "4wh", "2026-12-28T17:00"),  # hết đúng giờ tan làm, không nhảy sang hôm sau
    ("2026-12-28T08:00", "20wh", "2026-12-30T10:00"),
    ("2026-12-28T10:00", "14d", "2027-01-11T10:00"),
])
def test_monday_to_saturday(start, wait, end):
    assert add_wait(at(start), wait, WORK) == at(end)


def test_holiday_is_skipped():
    monday = {date(2026, 12, 28)}
    assert add_wait(at("2026-12-26T16:30"), "4wh", WORK, monday) == at("2026-12-29T11:30")
    assert add_wait(at("2026-12-25T10:00"), "2wd", WORK, monday) == at("2026-12-29T10:00")


def test_start_in_utc_is_read_as_vietnam_time():
    assert add_wait(datetime(2026, 12, 26, 9, 30, tzinfo=UTC), "4wh", WORK) == at("2026-12-28T11:30")


def test_working_hours_without_a_calendar_is_an_error():
    with pytest.raises(ValueError, match="giờ làm việc"):
        add_wait(at("2026-12-26T16:30"), "4wh", None)
