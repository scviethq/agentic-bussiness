"""Con số và ngày nghỉ doanh nghiệp tự đặt.

Mỗi lần đổi là một dòng `config.version` không sửa được nữa sau khi áp dụng. Hồ sơ đọc số theo lúc nó bắt đầu, nên chỉ
cần giữ các lần đổi với ngày hiệu lực; không phải chép số vào từng hồ sơ.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from typing import Any

import sqlalchemy as sa
from core import params as numbers
from core.compiler import Program
from core.params import Setting, Values
from core.rules import ancestors

from . import trace
from .errors import NotAllowed
from .releases import current

SHOWN = 50  # số lần đổi gần nhất gửi cho màn hình
LONE_WAIT = timedelta(hours=24)
MAX_CHANGES = 100


class Conflict(NotAllowed):
    """Con số đã đổi sau khi người này mở màn hình."""


@dataclass(frozen=True)
class Change:
    param: str
    org_unit_id: str | None
    value: Any  # None: thôi đặt riêng


@dataclass(frozen=True)
class Later:
    """Số sẽ dùng ở chỗ này từ lúc đó."""

    value: Any
    effective_at: datetime


@dataclass(frozen=True)
class UnitNumber:
    org_unit_id: str
    name: str
    value: Any  # số đơn vị này đang dùng, kể cả khi theo đơn vị cấp trên
    version: int | None
    fallen_back: bool
    held: bool  # chính đơn vị này có đặt riêng, đang dùng hoặc đã hẹn
    planned: list[Later]


@dataclass(frozen=True)
class Number:
    param: str
    label: str
    type: str
    apply: str
    default: Any
    value: Any  # mức chung đang dùng
    version: int | None  # trống là đang theo mặc định
    fallen_back: bool  # có số tự đặt mà bản phát hành này không nhận
    held: bool  # có mức chung tự đặt, đang dùng, đã hẹn, hay bản phát hành này không nhận
    planned: list[Later]
    unit: str | None = None
    min: float | None = None
    max: float | None = None
    options: list | None = None
    description: str | None = None
    second_approval: bool = False
    per_org_unit: bool = False
    units: list[UnitNumber] = field(default_factory=list)  # chỉ những đơn vị có thể khác mức chung


@dataclass(frozen=True)
class Version:
    no: int
    kind: str
    status: str
    reason: str
    proposed_by: str
    proposed_at: datetime
    effective_at: datetime | None
    decided_by: str | None
    decided_at: datetime | None
    decision_note: str | None
    changes: list[Change]


@dataclass(frozen=True)
class State:
    base: int  # số của lần đổi mới nhất; gửi kèm khi đề nghị đổi
    params: list[Number]
    versions: list[Version]  # mới nhất trước; gồm cả lần đang chờ
    holidays: list[tuple[date, str]]
    org_units: dict[str, str]  # mã đơn vị → tên, để chọn nơi đặt riêng


# ---- bộ máy đọc


def values(engine: sa.Engine, program: Program, *, run_id: str | None = None, org_unit_id: str | None = None) -> Values:
    """Con số cho một hồ sơ, hoặc cho một đơn vị ngay lúc này."""
    with engine.connect() as c:
        now = c.execute(sa.text("SELECT clock_timestamp()")).scalar_one()
        started = now
        if run_id:
            started, org_unit_id = c.execute(sa.text("SELECT started_at, org_unit_id FROM runtime.workflow_run WHERE id = :r"), {"r": run_id}).one()
        return numbers.effective(program.doc, _settings(c), started_at=started, now=now, org_unit_id=org_unit_id)


def at_moment(c: sa.Connection, doc: dict, now: datetime, org_unit_id: str | None, watched: set[str]) -> tuple[dict[str, Any], datetime | None]:
    """Con số ở một đơn vị vào lúc `now`, và lần gần nhất có người đổi một trong các tham số `watched`."""
    settings = _settings(c)
    changed = max((s.effective_at for s in settings if s.param in watched and s.effective_at <= now), default=None)
    return numbers.effective(doc, settings, started_at=now, now=now, org_unit_id=org_unit_id).params, changed


def set_by_units(c: sa.Connection, now: datetime) -> set[str]:
    """Các tham số đang có đơn vị đặt riêng."""
    return {s.param for s in numbers.live(_settings(c), now) if s.org_unit_id and s.value is not None and s.effective_at <= now}


def versions_used(program: Program, found: Values, node: Any) -> list[int]:
    """Những lần đổi mà phần này của bản thiết kế thật sự dùng tới."""
    return sorted({found.versions[p] for p in numbers.used(node) if p in found.versions})


def holidays(engine: sa.Engine) -> frozenset[date]:
    with engine.connect() as c:
        return frozenset(d for d, _ in _holidays(c))


def _settings(c: sa.Connection) -> list[Setting]:
    return [Setting(*r) for r in c.execute(sa.text(
        "SELECT p.param, p.org_unit_id, p.value, v.effective_at, v.no FROM config.param_value p JOIN config.version v ON v.no = p.version_no "
        "WHERE v.status = 'applied' ORDER BY v.no"))]


def _holidays(c: sa.Connection) -> list[tuple[date, str]]:
    return [(r.day, r.name) for r in c.execute(sa.text(
        "SELECT day, name FROM config.holiday WHERE version_no = (SELECT max(no) FROM config.version WHERE kind = 'holidays' AND status = 'applied') ORDER BY day"))]


# ---- đổi


def propose(engine: sa.Engine, changes: list[Change], *, by: str, others: bool, reason: str, base: int,
            effective_at: datetime | None = None, request_id: str | None = None) -> int:
    """Ghi một lần đổi. Có con số cần hai người thì chờ xác nhận, không thì áp dụng luôn. Trả số của lần đổi.

    `others`: có người khác xác nhận được không. Không có thì theo điều BA đã khai cho doanh nghiệp một người.
    """
    release = current(engine)
    doc = release.program.doc
    declared, now = doc.get("params", {}), datetime.now(UTC)
    if not changes:
        raise NotAllowed("Chưa đổi con số nào")
    if len(changes) > MAX_CHANGES or len({(x.param, x.org_unit_id) for x in changes}) < len(changes):
        raise NotAllowed("Một con số được đổi hai lần trong cùng một lần gửi")
    for x in changes:
        if x.param not in declared:
            raise NotAllowed(f"Bản phát hành đang chạy không có tham số {x.param}")
        if x.org_unit_id is not None and x.org_unit_id not in doc["org_units"]:
            raise NotAllowed("Không có đơn vị này trong bản phát hành đang chạy")
    if effective_at and effective_at < now - timedelta(minutes=5):
        raise NotAllowed("Ngày hiệu lực đã qua")
    needs_two = any(declared[x.param].get("second_approval") for x in changes)
    alone = needs_two and not others
    if alone and doc["business"].get("approval_policy", {}).get("second_approval_fallback", "block") == "block":
        raise NotAllowed("Con số này cần người thứ hai xác nhận, mà doanh nghiệp chưa có ai khác. Hãy mời thêm một người")
    if alone:
        effective_at = max(effective_at or now, now + LONE_WAIT)
    with engine.begin() as c:
        if done := _begin(c, base, request_id):
            return done
        for x in changes:
            if c.execute(sa.text("SELECT 1 FROM config.param_value p JOIN config.version v ON v.no = p.version_no WHERE v.status = 'waiting' "
                                 "AND p.param = :p AND p.org_unit_id IS NOT DISTINCT FROM CAST(:u AS text)"), {"p": x.param, "u": x.org_unit_id}).first():
                raise NotAllowed(f"{declared[x.param]['label']}: đang chờ xác nhận một lần đổi khác")
        _refuse_problems(c, doc, changes, effective_at or now, now)
        no = _add(c, "params", by, reason, effective_at, release.seq, request_id)
        c.execute(sa.text("INSERT INTO config.param_value VALUES (:n, :p, :u, CAST(:v AS jsonb))"),
                  [{"n": no, "p": x.param, "u": x.org_unit_id, "v": trace.as_json(x.value)} for x in changes])
        if not needs_two or alone:
            _apply(c, no, None, f"Chỉ có một người nên có hiệu lực sau {LONE_WAIT.total_seconds() / 3600:g} giờ" if alone else None)
        trace.audit(c, by, "config.propose", no=no, reason=reason, changes=[vars(x) for x in changes])
    return no


def set_holidays(engine: sa.Engine, days: Mapping[str, str], *, by: str, reason: str, base: int, request_id: str | None = None) -> int:
    """Thay cả danh sách ngày nghỉ. Không cần người thứ hai: ngày nghỉ chỉ dời hạn, không nới quyền của ai."""
    rows = []
    for day, name in days.items():
        try:
            rows.append({"d": date.fromisoformat(day), "t": name.strip() or "Ngày nghỉ"})
        except ValueError:
            raise NotAllowed(f"Không có ngày {day}") from None
    with engine.begin() as c:
        if done := _begin(c, base, request_id):
            return done
        no = _add(c, "holidays", by, reason, None, current(engine).seq, request_id)
        if rows:
            c.execute(sa.text("INSERT INTO config.holiday VALUES (:n, :d, :t)"), [{"n": no, **r} for r in rows])
        _apply(c, no, None, None)
        trace.audit(c, by, "config.holidays", no=no, reason=reason, days=dict(days))
    return no


def decide(engine: sa.Engine, no: int, *, by: str, approve: bool, note: str) -> None:
    """Người thứ hai xác nhận hay từ chối. Người đề nghị chỉ được tự rút lại."""
    doc = current(engine).program.doc
    with engine.begin() as c:
        _lock(c)
        row = c.execute(sa.text("SELECT * FROM config.version WHERE no = :n"), {"n": no}).mappings().first()
        if row is None:
            raise NotAllowed("Không có lần đổi này")
        if row["status"] != "waiting":
            raise NotAllowed("Lần đổi này đã có người xử lý")
        if approve and row["proposed_by"] == by:
            raise NotAllowed("Bạn là người đề nghị nên phải nhờ người khác xác nhận")
        if approve:
            now = datetime.now(UTC)
            _refuse_problems(c, doc, _changes(c, [no]).get(no, []), max(row["effective_at"] or now, now), now)
            _apply(c, no, by, note.strip() or None)
        else:
            if not note.strip():
                raise NotAllowed("Hãy ghi lý do")
            c.execute(sa.text("UPDATE config.version SET status = 'rejected', decided_by = :b, decided_at = clock_timestamp(), decision_note = :t WHERE no = :n"),
                      {"n": no, "b": by, "t": note.strip()})
        trace.audit(c, by, "config.approve" if approve else "config.reject", no=no, note=note)


def _lock(c: sa.Connection) -> None:
    c.execute(sa.text("LOCK TABLE config.version IN SHARE ROW EXCLUSIVE MODE"))


def _begin(c: sa.Connection, base: int, request_id: str | None) -> int | None:
    """Khóa bảng rồi xem lệnh này đã làm chưa, và người gửi có đang nhìn số cũ không."""
    _lock(c)
    if request_id and (done := c.execute(sa.text("SELECT no FROM config.version WHERE request_id = :r"), {"r": request_id}).scalar()):
        return done
    if c.execute(sa.text("SELECT coalesce(max(no), 0) FROM config.version")).scalar_one() != base:
        raise Conflict("Vừa có người đổi con số trên bản chạy này. Hãy xem lại số mới rồi gửi lại")
    return None


def _add(c: sa.Connection, kind: str, by: str, reason: str, effective_at: datetime | None, release_seq: int, request_id: str | None) -> int:
    if not reason.strip():
        raise NotAllowed("Hãy ghi lý do")
    return c.execute(sa.text(
        "INSERT INTO config.version (no, kind, reason, proposed_by, effective_at, release_seq, request_id) "
        "SELECT coalesce(max(no), 0) + 1, :k, :t, :b, :e, :s, :q FROM config.version RETURNING no"),
        {"k": kind, "t": reason.strip(), "b": by, "e": effective_at, "s": release_seq, "q": request_id}).scalar_one()


def _apply(c: sa.Connection, no: int, by: str | None, note: str | None) -> None:
    """Hiệu lực không bao giờ lùi về trước lúc áp dụng, nên hồ sơ đã bắt đầu không bị đổi số."""
    c.execute(sa.text("UPDATE config.version SET status = 'applied', effective_at = greatest(effective_at, clock_timestamp()), decided_by = :b, "
                      "decided_at = clock_timestamp(), decision_note = :t WHERE no = :n"), {"n": no, "b": by, "t": note})


def _refuse_problems(c: sa.Connection, doc: dict, changes: list[Change], effective_at: datetime, now: datetime) -> None:
    """Chỉ tính lỗi do lần đổi này gây ra: số hỏng từ trước, sau khi quay về bản cũ, không được chặn việc sửa số khác."""
    before = _settings(c)
    after = [*before, *(Setting(x.param, x.org_unit_id, x.value, effective_at, 1 << 30) for x in changes)]
    old = set(numbers.problems(doc, before, now))
    if wrong := [p for p in numbers.problems(doc, after, now) if p not in old]:
        raise NotAllowed("; ".join(wrong))


# ---- màn hình đọc


def state(engine: sa.Engine) -> State:
    doc = current(engine).program.doc
    with engine.connect() as c:
        now, base = c.execute(sa.text("SELECT clock_timestamp(), (SELECT coalesce(max(no), 0) FROM config.version)")).one()
        settings = _settings(c)
        rows = c.execute(sa.text("SELECT no, kind, status, reason, proposed_by, proposed_at, effective_at, decided_by, decided_at, decision_note "
                                 "FROM config.version ORDER BY status = 'waiting' DESC, no DESC LIMIT :n"), {"n": SHOWN}).mappings().all()
        changed, off = _changes(c, [r["no"] for r in rows]), _holidays(c)

    alive = numbers.live(settings, now)
    held, moments = {(s.param, s.org_unit_id) for s in alive if s.value is not None}, sorted({s.effective_at for s in alive if s.effective_at > now})

    def over_time(unit: str | None) -> list[tuple[datetime, Values]]:
        return [(m, numbers.effective(doc, settings, started_at=m, now=m, org_unit_id=unit)) for m in (now, *moments)]

    def planned(steps: list[tuple[datetime, Values]], pid: str) -> list[Later]:
        return [Later(v.params[pid], m) for (_, before), (m, v) in pairwise(steps) if v.params[pid] != before.params[pid]]

    units = doc["org_units"]
    chains = {u: tuple(ancestors(units, u)) for u in units}
    shared, by_unit = over_time(None), {u: over_time(u) for u, chain in chains.items() if any((pid, x) in held for pid in doc.get("params", {}) for x in chain)}
    shown = []
    for pid, p in doc.get("params", {}).items():
        own = [UnitNumber(u, units[u]["name"], steps[0][1].params[pid], steps[0][1].versions.get(pid), pid in steps[0][1].fallen_back, (pid, u) in held, planned(steps, pid))
               for u, steps in sorted(by_unit.items()) if any((pid, x) in held for x in chains[u])]
        v = shared[0][1]
        shown.append(Number(pid, p["label"], p["type"], p["apply"], p["default"], v.params[pid], v.versions.get(pid), pid in v.fallen_back, (pid, None) in held,
                            planned(shared, pid), units=own, **{k: p[k] for k in ("unit", "min", "max", "options", "description", "second_approval", "per_org_unit") if k in p}))
    return State(base, shown, [Version(**r, changes=changed.get(r["no"], [])) for r in rows], off,
                 {u: x["name"] for u, x in doc["org_units"].items()})


def unusable(c: sa.Connection, doc: dict) -> list[str]:
    """Những con số đang đặt mà bản phát hành sắp nhận không dùng được."""
    return numbers.problems(doc, _settings(c), datetime.now(UTC))


def _changes(c: sa.Connection, nos: list[int]) -> dict[int, list[Change]]:
    out: dict[int, list[Change]] = {}
    for r in c.execute(sa.text("SELECT version_no, param, org_unit_id, value FROM config.param_value WHERE version_no = ANY(:n) ORDER BY param, org_unit_id"), {"n": nos}):
        out.setdefault(r.version_no, []).append(Change(r.param, r.org_unit_id, r.value))
    return out
