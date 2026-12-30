"""Bắt đầu hồ sơ theo lịch.

Mỗi lần quét chỉ xét khoảng từ lần quét trước tới bây giờ, và ghi mốc mới cùng lúc với hồ sơ vừa mở. Nhờ vậy server tắt
rồi bật lại vẫn biết đã lỡ lần nào, và không lần nào được chạy hai lần.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta

import sqlalchemy as sa
from core.params import used
from core.schedule import due, scheduled, timetable, waiting_for
from core.worktime import LOCAL

from . import config, people
from .desk import Desk, open_run
from .releases import NoRelease, Release, at, current

CATCH_UP = timedelta(hours=1)  # tới trễ hơn thế thì bỏ lần đó, để báo cáo buổi sáng không chạy lúc chiều
LOOK_BACK = timedelta(days=7)
SHOWN = 50
MOVED = "Giờ chạy vừa đổi sang lúc đã qua hơn 1 giờ, nên hôm nay không chạy"
MISSED = "Server hoặc bộ máy tắt lúc tới giờ, bật lại thì đã trễ quá 1 giờ"
BROKEN = "Lỗi trong hệ thống nên chưa bắt đầu được, cần người vận hành xem nhật ký"
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Duty:
    duty_id: str
    role_id: str
    workflow_id: str
    name: str


@dataclass(frozen=True)
class Upcoming:
    duty_id: str
    name: str
    role: str
    next_at: datetime | None
    waiting_for: str | None
    units_differ: bool  # có đơn vị đặt giờ riêng, khác `next_at`


@dataclass(frozen=True)
class Past:
    duty_id: str
    name: str
    unit: str
    planned_at: datetime
    run_id: str | None
    status: str | None
    skipped_reason: str | None


@dataclass(frozen=True)
class Timetable:
    duties: list[Upcoming]
    past: list[Past]  # mới nhất trước


class Clock:
    def __init__(self, engine: sa.Engine, desk: Desk):
        self.engine, self.desk = engine, desk

    async def tick(self, now: datetime) -> None:
        for run_id in await asyncio.to_thread(self._tick, now):
            await self.desk.launch(run_id)  # không gọi được thì `Desk.sweep` gọi lại

    def _tick(self, now: datetime) -> list[str]:
        with self.engine.begin() as c:
            if c.execute(sa.text("INSERT INTO runtime.schedule_clock (at) VALUES (:n) ON CONFLICT DO NOTHING RETURNING at"), {"n": now}).first():
                return []
            last = c.execute(sa.text("SELECT at FROM runtime.schedule_clock FOR UPDATE")).scalar_one()  # worker khác phải chờ ở đây
            if now <= last:
                return []
            c.execute(sa.text("UPDATE runtime.schedule_clock SET at = :n"), {"n": now})
            try:
                release = current(self.engine)
            except NoRelease:
                return []
            return self._between(c, release, max(last, now - LOOK_BACK), now)

    def _between(self, c: sa.Connection, release: Release, last: datetime, now: datetime) -> list[str]:
        doc, opened = release.program.doc, []
        trial = not c.execute(sa.text("SELECT 1 FROM registry.app_user WHERE NOT trial LIMIT 1")).first()
        root = next(u for u, x in doc["org_units"].items() if x["parent_id"] is None)
        for role_id, duty_id, duty in scheduled(doc):
            if waiting_for(doc, duty):
                continue
            plan, schedule = Duty(duty_id, role_id, duty["workflow_id"], duty["name"]), duty["start"]["schedule"]
            after = max(last, self._release_since(c, release, duty_id, duty, last))
            holders = {u: who for u, who in people.first_holders(c, role_id, trial).items() if u in doc["org_units"]}
            for unit, who in (holders or {root: None}).items():
                try:
                    params, changed_at = config.at_moment(c, doc, now, unit, used(schedule))
                    since = max(after, changed_at or after)
                    moments = due(schedule, params, since, now)
                    moved = self._moved(c, duty_id, schedule, params, unit, last, since, now)
                except (ValueError, TypeError, KeyError):
                    log.exception("không đọc được lịch của việc %s", duty_id)
                    continue
                for moment in moved + moments:
                    try:
                        with c.begin_nested():
                            run_id = self._open(c, release, plan, unit, who, moment, now, MOVED if moment in moved else MISSED)
                    except Exception:
                        log.exception("không bắt đầu được việc %s theo lịch", duty_id)
                        _slot(c, plan, unit, moment)
                        _settle(c, plan, unit, moment, reason=BROKEN)
                    else:
                        opened += [run_id] if run_id else []
        return opened

    def _open(self, c: sa.Connection, release: Release, plan: Duty, unit: str, who: str | None, moment: datetime, now: datetime, too_late: str) -> str | None:
        if not _slot(c, plan, unit, moment):
            return None  # hôm nay đã chạy rồi, giờ hẹn được dời
        if who is None:
            _settle(c, plan, unit, moment, reason=f"Chưa có ai giữ vai trò {people.label(release.program, plan.role_id)}")
        elif now - moment > CATCH_UP:
            _settle(c, plan, unit, moment, reason=too_late)
        else:
            run_id = open_run(c, release, plan.workflow_id, unit, who, {}, f"lich:{plan.duty_id}:{unit}:{_day(moment)}", scheduled=True)
            _settle(c, plan, unit, moment, run_id=run_id)
            return run_id
        return None

    def _moved(self, c: sa.Connection, duty_id: str, schedule: dict, params: dict, unit: str, last: datetime, since: datetime, now: datetime) -> list[datetime]:
        """Lần hôm nay vừa bị dời về một giờ đã qua. Trước khi dời nó còn chưa tới, nên không tính ở đây thì hôm nay mất hẳn."""
        start = datetime.combine(now.astimezone(LOCAL), time(), LOCAL)
        if since <= last or not (moved := due(schedule, params, start - timedelta(microseconds=1), min(since, now))):
            return []
        before = c.execute(sa.text("SELECT max(seq) FROM design.release WHERE received_at <= :t"), {"t": last}).scalar()
        doc = before and at(self.engine, before).program.doc
        old = {d: x for _, d, x in scheduled(doc)}.get(duty_id) if doc else None
        if old is None or waiting_for(doc, old):
            return []
        then, _ = config.at_moment(c, doc, last, unit, set())
        waiting = due(old["start"]["schedule"], then, max(last, start - timedelta(microseconds=1)), start + timedelta(days=1, microseconds=-1))
        return moved if waiting else []

    def _release_since(self, c: sa.Connection, release: Release, duty_id: str, duty: dict, last: datetime) -> datetime:
        """Việc này có lịch như bây giờ từ lúc nào. Bản mới giữ nguyên lịch thì tính từ bản trước nó."""
        rows = c.execute(sa.text("SELECT seq, received_at FROM design.release ORDER BY seq DESC")).all()
        for newer, older in zip(rows, [*rows[1:], None], strict=True):
            if newer.received_at <= last:
                break
            before = older and {d: x for _, d, x in scheduled(at(self.engine, older.seq).program.doc)}.get(duty_id)
            if not before or any(before.get(k) != duty.get(k) for k in ("start", "workflow_id")):
                return newer.received_at
        return last


def _day(moment: datetime) -> str:
    return str(moment.astimezone(LOCAL).date())


def _slot(c: sa.Connection, plan: Duty, unit: str, moment: datetime) -> bool:
    """Giữ chỗ cho việc này, đơn vị này, ngày này. False là hôm nay đã chạy, hoặc đã bỏ mà giờ này không muộn hơn."""
    return c.execute(sa.text("INSERT INTO runtime.schedule_slot AS s (duty_id, org_unit_id, day, planned_at) VALUES (:d, :u, :y, :t) "
                             "ON CONFLICT (duty_id, org_unit_id, day) DO UPDATE SET planned_at = excluded.planned_at, skipped_reason = NULL "
                             "WHERE s.skipped_reason IS NOT NULL AND s.planned_at < excluded.planned_at RETURNING day"), {"d": plan.duty_id, "u": unit, "y": _day(moment), "t": moment}).first() is not None


def _settle(c: sa.Connection, plan: Duty, unit: str, moment: datetime, run_id: str | None = None, reason: str | None = None) -> None:
    c.execute(sa.text("UPDATE runtime.schedule_slot SET run_id = :r, skipped_reason = :n WHERE duty_id = :d AND org_unit_id = :u AND day = :y AND run_id IS NULL"),
              {"d": plan.duty_id, "u": unit, "y": _day(moment), "r": run_id, "n": reason})


def state(engine: sa.Engine, now: datetime) -> Timetable:
    """Lịch chạy cho màn hình Studio. Giờ hiện ra là giờ chung; `units_differ` báo có đơn vị chạy giờ khác."""
    program = current(engine).program
    doc = program.doc
    with engine.connect() as c:
        params, _ = config.at_moment(c, doc, now, None, set())
        by_units = config.set_by_units(c, now)
        rows = c.execute(sa.text("SELECT s.*, w.status FROM runtime.schedule_slot s LEFT JOIN runtime.workflow_run w ON w.id = s.run_id "
                                 "ORDER BY s.planned_at DESC, s.duty_id, s.org_unit_id LIMIT :n"), {"n": SHOWN}).mappings().all()
    own_time = {duty_id for _, duty_id, duty in scheduled(doc) if used(duty["start"]["schedule"]) & by_units}
    names = {duty_id: duty["name"] for role in doc.get("roles", {}).values() for duty_id, duty in role.get("duties", {}).items()}
    return Timetable(
        [Upcoming(p.duty_id, p.name, people.label(program, p.role_id), p.next_at, p.waiting_for, p.duty_id in own_time) for p in timetable(doc, params, now)],
        [Past(r["duty_id"], names.get(r["duty_id"], r["duty_id"]), doc["org_units"].get(r["org_unit_id"], {}).get("name", r["org_unit_id"]), r["planned_at"],
              r["run_id"] and str(r["run_id"]), r["status"], r["skipped_reason"]) for r in rows])
