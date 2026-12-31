"""Sản xuất."""

from __future__ import annotations

from datetime import datetime, time, timedelta

from .base import LOCAL, Read, ReadTool, WriteTool, day, moment, period

FIELDS = ("id", "job_code", "machine_name", "planned_start", "planned_end", "status", "due_date", "product_name")
CANCELLED = {"cancelled", "cancel", "hủy", "đã hủy", "huỷ", "đã huỷ"}


def _jobs(read: Read, args: dict) -> list[dict]:
    """Lệnh có phần nào nằm trong kỳ, kể cả lệnh bắt đầu từ trước."""
    days = period(args)
    rows = [r for r in (read("work_order", planned_start=(None, days[1])) if days else read("work_order")) if str(r.get("status") or "").strip().casefold() not in CANCELLED]
    if days:
        rows = [r for r in rows if (end := day(r.get("planned_end")) or day(r.get("planned_start"))) and end >= day(days[0])]
    return sorted(rows, key=lambda r: (str(r.get("planned_start") or ""), str(r.get("id"))))


def _list_jobs(read: Read, args: dict) -> list[dict]:
    return [{**{k: r.get(k) for k in FIELDS}, "job_code": r.get("job_code") or r.get("id")} for r in _jobs(read, args)]


def _machine_load(read: Read, args: dict) -> list[dict]:
    """Giờ đã xếp của mọi máy theo ngày. Chưa nguồn nào cho công suất của máy, nên để trống chứ không đoán."""
    first, last = (day(d) for d in period(args))
    spans = [(a, b) for r in _jobs(read, args) if (a := moment(r.get("planned_start"))) and (b := moment(r.get("planned_end")))]
    out = []
    for n in range((last - first).days + 1):
        start = datetime.combine(first + timedelta(days=n), time(), LOCAL)
        end = start + timedelta(days=1)
        hours = sum(max((min(b, end) - max(a, start)).total_seconds(), 0) for a, b in spans) / 3600
        out.append({"day": start.date().isoformat(), "hours": round(hours, 1), "capacity_hours": None})
    return out


TOOLS: dict[str, ReadTool | WriteTool] = {"manufacturing.list_jobs": _list_jobs, "manufacturing.machine_load": _machine_load}
