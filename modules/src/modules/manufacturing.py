"""Sản xuất."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta

from .base import LOCAL, NoWrite, Read, ReadTool, ToolRefused, WriteTool, day, moment, now, period
from .scheduling import WEEK, Job, Line, Placed, Shift, plan

FIELDS = ("id", "job_code", "machine_name", "planned_start", "planned_end", "status", "due_date", "product_name")
RUNNING = {"running", "in_progress", "progress", "checking", "đang làm", "đang chạy", "đang kiểm"}
FINISHED = {"to_close", "done", "closed", "đã xong", "hoàn thành"}
CANCELLED = {"cancelled", "cancel", "hủy", "đã hủy", "huỷ", "đã huỷ"}


def _status(row: dict) -> str:
    return str(row.get("status") or "").strip().casefold()


def _jobs(read: Read, args: dict) -> list[dict]:
    """Lệnh có phần nào nằm trong kỳ, kể cả lệnh bắt đầu từ trước."""
    days = period(args)
    rows = [r for r in (read("work_order", planned_start=(None, days[1])) if days else read("work_order")) if _status(r) not in CANCELLED]
    if days:
        rows = [r for r in rows if (end := day(r.get("planned_end")) or day(r.get("planned_start"))) and end >= day(days[0])]
    return sorted(rows, key=lambda r: (str(r.get("planned_start") or ""), str(r.get("id"))))


def _list_jobs(read: Read, args: dict) -> list[dict]:
    return [{**{k: r.get(k) for k in FIELDS}, "job_code": r.get("job_code") or r.get("id")} for r in _jobs(read, args)]


def _machine_load(read: Read, args: dict) -> list[dict]:
    """Giờ đã xếp của mọi máy theo ngày. Không biết máy nào chạy bao nhiêu giờ thì để trống công suất chứ không đoán."""
    first, last = (day(d) for d in period(args))
    spans = [(str(r.get("machine_name") or "").strip(), a, b) for r in _jobs(read, args) if (a := moment(r.get("planned_start"))) and (b := moment(r.get("planned_end")))]
    shifts, out = _machines(read, args.get("working_time")), []
    # Lệnh nào có giờ nằm trong ca thì chỉ tính giờ trong ca. Nằm trọn ngoài ca là làm thêm: tính theo đồng hồ.
    spans = [(shift if (shift := shifts.get(m)) and _in_shift(shift, a, b) else None, a, b) for m, a, b in spans]
    for n in range((last - first).days + 1):
        start = datetime.combine(first + timedelta(days=n), time(), LOCAL)
        hours = sum(_overlap(a, b, *_open(shift, start)) for shift, a, b in spans)
        out.append({"day": start.date().isoformat(), "hours": round(hours, 1), "capacity_hours": _capacity(shifts, start.date())})
    return out


def _open(shift: Shift | None, midnight: datetime) -> tuple[datetime, datetime]:
    """Khoảng giờ được tính của một ngày: ca của máy, ngày nghỉ thì không có giờ nào, không biết ca thì cả ngày."""
    if shift is None:
        return midnight, midnight + timedelta(days=1)
    if not _works(shift, midnight.date()):
        return midnight, midnight
    start = datetime.combine(midnight.date(), shift.start, LOCAL)
    return start, start + timedelta(hours=shift.hours)


def _overlap(a: datetime, b: datetime, start: datetime, end: datetime) -> float:
    return max((min(b, end) - max(a, start)).total_seconds(), 0) / 3600


def _works(shift: Shift, d: date) -> bool:
    return WEEK[d.weekday()] in shift.days and d not in shift.holidays


# ---- máy và giờ làm


def _machine_rows(read: Read) -> list[dict]:
    """Danh sách máy, nếu bản thiết kế có khai lấy ở đâu."""
    try:
        return [r for r in read("machine") if r.get("name")]
    except ToolRefused:
        return []


def _names(jobs: list[dict], machines: list[dict]) -> list[str]:
    return list(dict.fromkeys([*(str(m["name"]).strip() for m in machines), *(str(r["machine_name"]).strip() for r in jobs if r.get("machine_name"))]))


def _clock(text: object) -> time | None:
    try:
        return time.fromisoformat(str(text).strip().zfill(5))
    except ValueError:
        return None


def _usual(working_time: dict | None) -> Shift | None:
    """Giờ làm việc của doanh nghiệp, do cổng tool điền."""
    if not working_time or not (a := _clock(working_time.get("start"))) or not (b := _clock(working_time.get("end"))):
        return None
    hours = (b.hour * 60 + b.minute - a.hour * 60 - a.minute) / 60
    return Shift(tuple(working_time["days"]), a, hours, frozenset(date.fromisoformat(d) for d in working_time.get("holidays", []))) if hours > 0 else None


def _machines(read: Read, working_time: dict | None) -> dict[str, Shift]:
    """Các máy biết chắc chạy bao nhiêu giờ mỗi ngày."""
    usual, out = _usual(working_time) or Shift(WORKDAYS, time(8), 0), {}
    for m in _machine_rows(read):
        hours = m.get("hours_per_day")
        if isinstance(hours, (int, float)) and 0 < hours <= 24:
            out[str(m["name"]).strip()] = Shift(usual.days, _clock(m.get("shift_start")) or (time(0) if hours == 24 else usual.start), hours, usual.holidays)
    return out


def _capacity(shifts: dict[str, Shift], d: date) -> float | None:
    return round(sum(s.hours for s in shifts.values() if _works(s, d)), 1) if shifts else None


# ---- đề xuất lịch

WORKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat")
FREEZE = 24  # giờ
MOST = 500  # lệnh
WHY = {"overdue": "Hạn giao đã qua, hoặc rơi vào lúc lịch chưa được đổi", "short": "Làm ngay từ đầu cũng không kịp hạn", "busy": "Các máy làm được lệnh này đã kín việc",
       "begun": "Đang làm nên giữ nguyên", "soon": "Sắp tới giờ làm nên giữ nguyên", "unknown": "Thiếu máy hoặc thời lượng nên giữ nguyên"}


def _propose(read: Read, args: dict) -> dict:
    """Lịch mới cho các lệnh chưa làm. Không ghi gì. Thiếu thông tin nào thì tính thay, và nói ra ở `notes`."""
    at, freeze, notes = now(), args.get("freeze_hours", FREEZE), []
    if not isinstance(freeze, (int, float)) or not 0 <= freeze <= 24 * 30:
        raise ToolRefused("Số giờ giữ nguyên phải từ 0 đến 720")
    rows = [r for r in _jobs(read, {}) if _status(r) not in FINISHED]
    if len(rows) > MOST:
        raise ToolRefused(f"Có {len(rows)} lệnh chưa xong, nhiều hơn mức {MOST} lệnh xếp được một lần")
    machines, usual = _machine_rows(read), _usual(args.get("working_time"))
    if usual is None:
        usual = Shift(WORKDAYS, time(8), 8)
        notes.append("Chưa khai giờ làm việc của doanh nghiệp nên tính 8 giờ mỗi ngày, từ thứ hai đến thứ bảy")
    names = _names(rows, machines)
    known = _machines(read, args.get("working_time"))
    shifts = {n: known.get(n, usual) for n in names}
    if guessed := [n for n in names if n not in known]:
        notes.append((f"{len(guessed)} máy chưa khai giờ chạy nên" if machines else "Chưa có danh sách máy nên mọi máy") + " được tính theo giờ làm việc của doanh nghiệp")
    after = _quarter(at + timedelta(hours=freeze))
    jobs, skipped = {}, {"chưa ghi máy": 0, "chưa biết làm trong bao lâu": 0}
    for r in rows:
        job = _job(r, names, shifts, at, after)
        if isinstance(job, str):
            skipped[job] += 1
        else:
            jobs[r["id"]] = job
    if not any(j.can and len(j.can) > 1 for j in jobs.values()) and len(names) > 1:
        notes.append("Chưa khai lệnh nào làm được trên máy nào, nên chỉ đổi giờ, không đổi máy")
    notes += [f"{n} lệnh {what} nên giữ nguyên" for what, n in skipped.items() if n]
    placed = {p.job.id: p for p in plan(jobs.values(), shifts, after)}
    held = {r["id"]: "begun" if _status(r) in RUNNING else "soon" if (j := jobs.get(r["id"])) and j.fixed else None if j else "unknown" for r in rows}
    out = [_shown(r, placed.get(r["id"]), held[r["id"]]) for r in rows]
    moved = [x for x in out if x["moved"]]
    late = lambda key: (sum(x[key] > 0 for x in out), sum(x[key] for x in out))
    (now_n, now_days), (then_n, then_days) = late("old_late_days"), late("late_days")
    notes.insert(0, f"Dời {len(moved)} lệnh. Lệnh xong sau hạn: {then_n}, tổng {then_days} ngày. Theo lịch đang có: {now_n}, tổng {now_days} ngày" if moved
                 else "Lịch đang có không cần đổi" if not now_n else f"Không có cách xếp nào tốt hơn lịch đang có. Lệnh xong sau hạn: {now_n}, tổng {now_days} ngày")
    return {"rows": sorted(out, key=lambda x: (not x["moved"], str(x["planned_start"] or ""), str(x["id"]))), "notes": notes, "move_count": len(moved), "has_moves": bool(moved),
            "moves": [{k: x[k] for k in ("job_code", "machine_name", "planned_start", "planned_end", "old_start", "id")} for x in sorted(moved, key=lambda x: (x["planned_start"], x["id"]))]}


def _quarter(t: datetime) -> datetime:
    """Làm tròn lên mốc 15 phút, để giờ trong lịch đọc được."""
    t = t.astimezone(LOCAL).replace(second=0, microsecond=0) + timedelta(minutes=1)
    return t + timedelta(minutes=-t.minute % 15)


def _job(r: dict, names: list[str], shifts: dict[str, Shift], at: datetime, after: datetime) -> Job | str:
    """Một lệnh ở dạng bộ xếp lịch hiểu, hoặc vì sao không xếp được."""
    spelled = {n.casefold(): n for n in names}
    machine = str(r["machine_name"]).strip() if r.get("machine_name") else None
    can = tuple(dict.fromkeys(spelled[x] for x in _split(r.get("machine_options")) if x in spelled)) or ((machine,) if machine else ())
    if not can:
        return "chưa ghi máy"
    start, end, hours = moment(r.get("planned_start")), moment(r.get("planned_end")), r.get("hours")
    minutes = round(hours * 60) if isinstance(hours, (int, float)) and hours > 0 else _worked(shifts[machine or can[0]], start, end)
    running = _status(r) in RUNNING
    if running or start and at <= start < after:
        stop = end if end and start and end > start else start + timedelta(minutes=minutes) if start and minutes else start
        return Job(r["id"], machine, start, minutes, day(r.get("due_date")), can, max(stop, at) if running and stop else stop, True)
    return Job(r["id"], machine, start, minutes, day(r.get("due_date")), can, end) if minutes else "chưa biết làm trong bao lâu"


def _split(text: object) -> Iterable[str]:
    return (x.strip().casefold() for x in str(text or "").replace(";", ",").split(","))


def _worked(shift: Shift, start: datetime | None, end: datetime | None) -> int:
    """Số phút làm việc giữa hai mốc. Nằm trọn ngoài giờ làm thì tính theo đồng hồ."""
    if not start or not end or end <= start:
        return 0
    return _in_shift(shift, start, end) or round((end - start).total_seconds() / 60)


def _in_shift(shift: Shift, start: datetime, end: datetime) -> int:
    """Số phút của khoảng này nằm trong ca."""
    if end <= start:
        return 0
    line = Line(shift, start.date() - timedelta(days=1), (end - start).days + 3, start, LOCAL)
    return line.at(end) - line.at(start)


def _late(due: date | None, end: datetime | None) -> int:
    return max((end.date() - due).days, 0) if due and end else 0


def _shown(r: dict, p: Placed | None, held: str | None) -> dict:
    due, old = day(r.get("due_date")), {"machine_name": r.get("machine_name"), "planned_start": r.get("planned_start"), "planned_end": r.get("planned_end")}
    new = {"machine_name": p.machine, "planned_start": p.start.isoformat(), "planned_end": p.end.isoformat()} if p and p.moved else old
    why = held or (p.why if p else None)
    return {"id": r["id"], "job_code": r.get("job_code") or r["id"], "product_name": r.get("product_name"), "status": r.get("status"), "due_date": r.get("due_date"), **new,
            "old_machine": old["machine_name"], "old_start": old["planned_start"], "old_end": old["planned_end"], "moved": bool(p and p.moved), "late_days": _late(due, moment(new["planned_end"])),
            "old_late_days": _late(due, moment(old["planned_end"])), "why": WHY[why] if why and _late(due, moment(new["planned_end"])) else None}


def _move(read: Read, args: dict) -> dict | NoWrite:
    """Dời một lệnh. Không nói giờ kết thúc thì giữ nguyên độ dài cũ. Chuyện ở xưởng đã khác lúc người ta xem thì trả lời là
    không dời, kèm lý do, để luồng dời nhiều lệnh còn làm tiếp các lệnh kia."""
    no = lambda why: NoWrite({"moved": False, "reason": why})
    row = next(iter(read("work_order", id=args["job_id"])), None)
    if row is None or _status(row) in CANCELLED:
        return no("Không tìm thấy lệnh sản xuất này, có thể nó vừa bị hủy")
    name, was = row.get("job_code") or row["id"], (row.get("machine_name"), moment(row.get("planned_start")), moment(row.get("planned_end")))
    start = moment(args["planned_start"])
    end = moment(args["planned_end"]) if "planned_end" in args else start and was[1] and was[2] and start + (was[2] - was[1])
    if start is None or "planned_end" in args and end is None:
        raise ToolRefused("Giờ không hợp lệ")
    if end and end <= start:
        raise ToolRefused("Giờ kết thúc phải sau giờ bắt đầu")
    machine = row.get("machine_name")
    if want := args.get("machine_id"):
        known = {n.casefold(): n for n in _names(read("work_order"), _machine_rows(read))}
        if (machine := known.get(want.strip().casefold())) is None:
            raise ToolRefused(f"Không có máy “{want}”")
    if was != (machine, start, end):  # đã đúng như yêu cầu: lần trước ghi xong mà mất câu trả lời, ghi lại y như vậy không sao
        if _status(row) in RUNNING | FINISHED:
            return no(f"Lệnh {name} đã bắt đầu làm nên không dời được")
        if "seen_start" in args and moment(args["seen_start"]) != was[1]:
            return no(f"Lệnh {name} vừa được đổi ở phần mềm nguồn. Hãy tải lại màn hình rồi dời lại")
        if start < now():
            return no(f"Giờ bắt đầu mới của lệnh {name} đã qua")
    return {"id": row["id"], "machine_name": machine, "planned_start": start.isoformat(), "planned_end": end.isoformat() if end else None}


KEEPS_HOURS = {"manufacturing.machine_load", "manufacturing.propose_schedule"}
TOOLS: dict[str, ReadTool | WriteTool] = {"manufacturing.list_jobs": _list_jobs, "manufacturing.machine_load": _machine_load,
                                          "manufacturing.reschedule_job": WriteTool(_move, lambda made: {"moved": True, "reason": None}),
                                          "manufacturing.propose_schedule": _propose}
