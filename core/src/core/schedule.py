"""Việc bắt đầu theo lịch: rơi vào lúc nào, và lịch của cả doanh nghiệp. Mọi giờ là giờ Việt Nam."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Literal

from .trial import all_steps
from .worktime import DAYS, LOCAL

FAR = timedelta(days=366)  # lịch thưa nhất, như ngày cuối tháng mà phải là thứ Hai, cũng rơi vào trong một năm


@dataclass(frozen=True)
class Planned:
    duty_id: str
    role_id: str
    workflow_id: str | None
    name: str
    next_at: datetime | None  # trống là giờ đang khai không đọc được
    waiting_for: Literal["ai", "person", "input"] | None  # chưa tự chạy được vì còn thiếu gì


def due(schedule: Mapping[str, Any], params: Mapping[str, Any], after: datetime, until: datetime) -> list[datetime]:
    """Các lần rơi vào sau `after`, tới hết `until`."""
    said = schedule["time"]
    said = params[said.removeprefix("$params.")] if said.startswith("$params.") else said
    moment, day, last, out = time.fromisoformat(said), after.astimezone(LOCAL).date(), until.astimezone(LOCAL).date(), []
    while day <= last:
        at = datetime.combine(day, moment, LOCAL)
        if after < at <= until and _falls_on(schedule, day):
            out.append(at)
        day += timedelta(days=1)
    return out


def _falls_on(schedule: Mapping[str, Any], day: date) -> bool:
    want = schedule.get("month_day")
    return DAYS[day.weekday()] in schedule.get("days", DAYS) and (
        want is None or ((day + timedelta(days=1)).day == 1 if want == "last" else day.day == want))


def scheduled(doc: Mapping[str, Any]) -> Iterator[tuple[str, str, dict]]:
    """Mọi phần việc có lịch: (vai trò, mã việc, việc)."""
    for role_id, role in doc.get("roles", {}).items():
        for duty_id, duty in role.get("duties", {}).items():
            if role.get("enabled", True) and "schedule" in duty.get("start", {}):
                yield role_id, duty_id, duty


def waiting_for(doc: Mapping[str, Any], duty: Mapping[str, Any]) -> Literal["ai", "person", "input"] | None:
    workflows = doc.get("workflows", {})
    if "workflow_id" not in duty:
        return "person" if duty["performed_by"] == "person" else "ai"
    if any(s["type"] == "agent" for s in all_steps(workflows, duty["workflow_id"])):
        return "ai"
    asked = workflows[duty["workflow_id"]]["start"].get("manual", {}).get("input") or {}
    return "input" if any(f.get("required") for f in asked.values()) else None


def timetable(doc: Mapping[str, Any], params: Mapping[str, Any], now: datetime) -> list[Planned]:
    """Lần tới của từng việc, việc sớm nhất đứng trước."""

    def next_at(schedule: dict) -> datetime | None:
        try:
            return next((d for days in (31, FAR.days) for d in due(schedule, params, now, now + timedelta(days=days))), None)
        except (ValueError, TypeError, KeyError):
            return None

    found = [Planned(duty_id, role_id, duty.get("workflow_id"), duty["name"], next_at(duty["start"]["schedule"]), waiting_for(doc, duty))
             for role_id, duty_id, duty in scheduled(doc)]
    return sorted(found, key=lambda p: (p.next_at is None, p.next_at or now, p.duty_id))
