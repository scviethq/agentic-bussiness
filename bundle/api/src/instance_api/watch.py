"""Bản chạy tự xét mình, cho trang Vận hành của Studio.

Câu trả lời đi ra khỏi bản chạy nên chỉ có mã vấn đề và con số. Không có tên người, tên khách, số tiền hay nội dung hồ sơ.
"""
from datetime import datetime, timedelta

import sqlalchemy as sa
from engine import clock, people
from engine.ai import Ai
from engine.connections import load as load_connection
from engine.releases import NoRelease, current

from instance_api import sso_api
from instance_api.identity import engine_state

CLOCK_LATE = timedelta(minutes=30)
DAY = timedelta(days=1)


def look(state, now: datetime) -> dict:
    alive = engine_state(state.engine, state.settings.bundle_version) == "ok"
    found = [] if alive else [{"code": "engine_down"}]
    try:
        doc = current(state.engine).program.doc
    except NoRelease:
        return {"problems": found}
    with state.engine.connect() as c:
        found += _runs(c) + _schedule(c, now, alive) + _connections(c, state.box, doc) + _sso(c, state)
    return {"problems": found + _ai(state.engine)}


def _runs(c: sa.Connection) -> list[dict]:
    """Chỉ tính hồ sơ của người thật."""
    n = c.execute(sa.text("SELECT count(*) FROM runtime.workflow_run w JOIN registry.app_user u ON u.id = w.requester "
                          f"WHERE w.status = 'exception' AND {people.WORLD} = 'real'")).scalar_one()
    return [{"code": "runs_stuck", "n": n}] if n else []


def _schedule(c: sa.Connection, now: datetime, alive: bool) -> list[dict]:
    found, looked = [], c.execute(sa.text("SELECT at FROM runtime.schedule_clock")).scalar()
    if alive and looked is not None and now - looked > CLOCK_LATE:
        found.append({"code": "schedule_stopped"})
    missed, nobody = c.execute(sa.text("SELECT count(*) FILTER (WHERE skipped_reason = ANY(:lost)), count(*) FILTER (WHERE skipped_reason LIKE :nobody) "
                                       "FROM runtime.schedule_slot WHERE run_id IS NULL AND planned_at > :from"),
                               {"lost": [clock.MISSED, clock.BROKEN], "nobody": f"{clock.NOBODY}%", "from": now - DAY}).one()
    return found + [{"code": code, "n": n} for code, n in (("schedule_missed", missed), ("schedule_nobody", nobody)) if n]


def _connections(c: sa.Connection, box, doc: dict) -> list[dict]:
    broken = []
    for system_id, reason in c.execute(sa.text("SELECT system_id, findings->>'reason' FROM registry.connection ORDER BY system_id")).all():
        if system_id in doc["systems"] and (reason or load_connection(c, box, system_id).login is None):
            broken.append(doc["systems"][system_id]["name"])
    return [{"code": "connection_broken", "systems": broken}] if broken else []


def _sso(c: sa.Connection, state) -> list[dict]:
    saved = sso_api.load(c, state.box)
    if saved is None:
        return []
    for_everyone = state.sso_problem is not None and state.sso_problem[2]
    return [{"code": "sso_broken"}] if saved.provider is None or for_everyone else []


def _ai(engine: sa.Engine) -> list[dict]:
    s, found = Ai(engine).status(), []
    if s["real_on_at"] and (s["down"] or not s["key"]):
        found.append({"code": "ai_down"})
    if s["near"] and s["budget"]:
        found.append({"code": "ai_budget", "percent": round(100 * s["spent"] / s["budget"]), "stops": s["stops"]})
    return found
