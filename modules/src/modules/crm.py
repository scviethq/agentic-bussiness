"""Khách hàng."""

from __future__ import annotations

from datetime import datetime

from .base import Read, ReadTool, WriteTool, matches, moment, names, now, period


def _find_customer(read: Read, args: dict) -> list[dict]:
    return [{"customer_id": c["customer_id"], "customer_name": c["name"]} for c in read("customer")
            if matches(args["q"], c["name"], c["customer_id"])]


def _at(row: dict, at: str, clock: str) -> datetime | None:
    """Có nguồn ghi ngày một cột, giờ một cột."""
    if row.get(at) or not row.get("start_day"):
        return moment(row.get(at))
    return moment(f"{row['start_day']}T{row[clock]}" if row.get(clock) else row["start_day"])


def _list_visits(read: Read, args: dict) -> list[dict]:
    days = period(args)
    rows = read("visit", start_at=days) or read("visit", start_day=days)
    customers = names(read, {r["customer_id"] for r in rows if r.get("customer_id")})
    out, today = [], now()
    for r in rows:
        start, end = _at(r, "start_at", "start_time"), _at(r, "end_at", "end_time")
        if start is None or r.get("status") == "cancelled":
            continue
        done = r.get("done_at") or r.get("status") == "done"
        out.append({"id": r.get("id"), "customer_id": r.get("customer_id"), "customer_name": customers.get(r.get("customer_id")) or r.get("title"),
                    "start_at": start.isoformat(), "end_at": end.isoformat() if end else None,
                    "status": "done" if done else "past" if (end or start) < today else "planned"})
    return sorted(out, key=lambda r: r["start_at"])


TOOLS: dict[str, ReadTool | WriteTool] = {"crm.find_customer": _find_customer, "crm.list_visits": _list_visits}
