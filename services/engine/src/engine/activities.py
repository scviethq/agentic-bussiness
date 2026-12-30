"""Các bước chạm vào CSDL và phần mềm nguồn. Bước nào cũng chạy lại được mà không làm hai lần."""

from __future__ import annotations

import contextvars
import logging
import threading
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import wraps
from typing import Any

import sqlalchemy as sa
from adapters import Adapter
from core.flow import Outcome
from core.refs import MissingValue
from core.rules import NoRule, ancestors, decide, pick_rule
from core.worktime import LOCAL
from modules import ToolRefused
from temporalio import activity
from temporalio.exceptions import ApplicationError

from . import config, people, trace, waits
from .ai import AiOff
from .gateway import Call, Caller, Denied, Gateway, Result
from .reader import Unreadable
from .releases import NoRelease, at, current

BEAT = 5  # giây giữa hai lần báo còn sống
HEARTBEAT_TIMEOUT = timedelta(seconds=3 * BEAT)

#: agent_runner(chỗ trong hồ sơ, agent_id, given, output, nguồn) -> các trường đã khai ở `output` của bước.
AgentRunner = Callable[["Place", str, dict, dict, Mapping[str, Adapter]], dict]


class Refused(Exception):
    """Làm lại cũng vô ích: hồ sơ vào hàng ngoại lệ với lời này."""


log = logging.getLogger(__name__)
#: Lỗi trong mã, không phải sự cố: thử lại ngay cũng vậy. Hồ sơ vào hàng ngoại lệ thay vì chạy lại mãi mà không ai hay.
BUGS = (LookupError, TypeError, ValueError, AttributeError)
FINAL = (Refused, ToolRefused, Denied, NoRule, MissingValue, NoRelease, AiOff, Unreadable)


def step(fn: Callable) -> Callable:
    """Một activity: báo còn sống đều đặn, để worker chết thì Temporal biết sớm và giao cho worker khác."""

    @wraps(fn)
    def run(*args: Any) -> Any:
        done, context = threading.Event(), contextvars.copy_context()

        def beat() -> None:
            while not done.wait(BEAT):
                activity.heartbeat()

        threading.Thread(target=context.run, args=(beat,), daemon=True).start()
        try:
            return fn(*args)
        except FINAL as e:
            raise ApplicationError(str(e), type="Refused", non_retryable=True) from e
        except BUGS as e:
            log.exception("lỗi trong bước %s", fn.__name__)
            raise ApplicationError(repr(e), type="Bug") from e
        finally:
            done.set()

    # Không ngắt ngang bước đang ghi: khóa và dòng `started` phải được dọn đúng cách.
    return activity.defn(no_thread_cancel_exception=True)(run)


@dataclass(frozen=True)
class Place:
    """Một chỗ trong một hồ sơ."""

    run_id: str
    org_unit_id: str
    step: str
    visit: int
    attempt: int


@dataclass(frozen=True)
class NewTask:
    id: str
    place: Place
    kind: str  # human, undo, stuck
    role_id: str | None = None
    at: str = "unit"
    fields: dict = field(default_factory=dict)
    note: str | None = None
    due_at: datetime | None = None


@dataclass(frozen=True)
class NewApproval:
    id: str
    place: Place
    levels: list
    due_at: datetime
    can_return: bool


@dataclass(frozen=True)
class NewWait:
    id: str
    place: Place
    event: str
    module_instance_id: str
    match: dict


class Activities:
    def __init__(self, engine: sa.Engine, sources: Mapping[str, Adapter], agent_runner: AgentRunner | None = None):
        self.engine, self.sources, self.agent_runner = engine, sources, agent_runner

    def sources_of(self, run_id: str) -> Mapping[str, Adapter]:
        """Người lập hồ sơ là ai thì quyết định hồ sơ đọc ghi ở đâu."""
        of_run = getattr(self.sources, "of_run", None)
        return of_run(run_id) if of_run else self.sources

    def gateway(self, run_id: str) -> Gateway:
        return Gateway(self.engine, self.sources_of(run_id))

    # ---- đầu và cuối hồ sơ

    @step
    def begin(self, run_id: str) -> bool:
        """Trả True khi hồ sơ đã bị hủy trước khi kịp chạy."""
        with self.engine.begin() as c:
            return c.execute(sa.text("UPDATE runtime.workflow_run SET status = CASE WHEN status = 'starting' THEN 'running' ELSE status END "
                                     "WHERE id = :r RETURNING cancel_by IS NOT NULL"), {"r": run_id}).scalar_one()

    @step
    def finish(self, run_id: str, status: str, end: str) -> None:
        with self.engine.begin() as c:
            if c.execute(sa.text("UPDATE runtime.workflow_run SET status = :s, ended_at = now(), reason = CASE WHEN :s = 'cancelled' THEN cancel_reason END "
                                 "WHERE id = :r AND ended_at IS NULL RETURNING id"), {"r": run_id, "s": status}).first():
                trace.add(c, run_id, None, None, "end", status=status, end=end)

    # ---- quy tắc, tool, agent

    @step
    def call_tool(self, call: Call) -> Result:
        return self.gateway(call.caller.run_id).call(call)

    @step
    def undo_with_tool(self, call: Call) -> Result:
        """`args` là mọi thứ bước cũ có; chỉ lấy những trường tool hoàn tác nhận."""
        spec = current(self.engine).program.catalog.tools[call.tool]["input"]
        args = {k: v for k, v in call.args.items() if k in spec}
        return self.gateway(call.caller.run_id).call(Call(call.tool, call.module_instance_id, args, call.key, call.caller))

    @step
    def find_written(self, call: Call) -> dict | None:
        return self.gateway(call.caller.run_id).find_written(call)

    @step
    def ask_rule(self, place: Place, rule_id: str, given: dict, release_seq: int) -> dict:
        begun = at(self.engine, release_seq)
        newest = current(self.engine)
        release = begun if begun.program.rules[rule_id]["apply"] == "on_start" or rule_id not in newest.program.rules else newest
        program = release.program
        rid = pick_rule(program, rule_id, org_unit_id=place.org_unit_id, on=datetime.now(LOCAL).date())
        rule = program.rules[rid]
        given = {k: given.get(k) for k in rule.get("input", {})}
        found = config.values(self.engine, program, run_id=place.run_id)
        gateway = self.gateway(place.run_id)
        facts, missing = gateway.facts(program, rule, given, found.params)
        if missing:
            raise Refused(gateway.no_figure(rule, missing))
        got = decide(rule, given, facts, found.params)
        with self.engine.begin() as c:
            trace.add(c, place.run_id, place.step, place.visit, "rule", rule_id=rid, name=rule["name"], source=rule.get("source"),
                      release=release.seq, input=given, facts=facts, row=got["row"], action=got["action"], levels=got["levels"],
                      config=config.versions_used(program, found, rule))
        return got

    @step
    def fresh_params(self, run_id: str, release_seq: int, names: list[str]) -> dict:
        """Con số lúc này của những tham số áp dụng ngay cho cả hồ sơ đang dở."""
        found = config.values(self.engine, at(self.engine, release_seq).program, run_id=run_id).params
        return {k: found[k] for k in names}

    @step
    def run_agent(self, place: Place, agent_id: str, given: dict, output: dict) -> dict:
        if self.agent_runner is None:
            raise Refused("Chưa bật AI nên bước này cần người làm thay")
        got = {k: v for k, v in self.agent_runner(place, agent_id, given, output, self.sources_of(place.run_id)).items() if k in output}
        with self.engine.begin() as c:
            trace.add(c, place.run_id, place.step, place.visit, "agent", agent_id=agent_id, result=got)
        return got

    @step
    def allow_again(self, run_id: str, step: str, visit: int, undoing: bool) -> None:
        self.gateway(run_id).allow_again(run_id, step, visit, undoing)

    # ---- mở ra những thứ phải chờ

    @step
    def open_task(self, new: NewTask) -> None:
        program, p = current(self.engine).program, new.place
        with self.engine.begin() as c:
            role_id, where, unit, world = new.role_id, new.at, p.org_unit_id, people.world_of_run(c, p.run_id)
            if new.kind == "stuck":
                role_id, where = program.doc["business"].get("approval_policy", {}).get("owner_role_id", ""), "group"
            elif new.kind == "undo":  # giao cho người giữ vai trò ở gần nhất, tính ngược lên
                unit = next((u for u in ancestors(people.org_units(c, program, unit), unit) if people.holders(c, program, role_id, "unit", u, world)), None)
            if new.kind != "stuck" and (unit is None or not people.holders(c, program, role_id, where, unit, world)):
                raise Refused(f"Chưa có ai giữ vai trò {people.label(program, role_id)} để giao việc")
            made = c.execute(sa.text(
                "INSERT INTO runtime.task (id, run_id, step, visit, attempt, kind, role_id, at, org_unit_id, fields, note, due_at) "
                "VALUES (:i, :r, :s, :v, :a, :k, :role, :at, :o, CAST(:f AS jsonb), :n, :d) ON CONFLICT (id) DO NOTHING RETURNING id"),
                {"i": new.id, "r": p.run_id, "s": p.step, "v": p.visit, "a": p.attempt, "k": new.kind, "role": role_id, "at": where, "o": unit,
                 "f": trace.as_json(new.fields), "n": new.note, "d": new.due_at}).first()
            if not made:
                return
            if new.kind == "stuck":
                c.execute(sa.text("UPDATE runtime.workflow_run SET status = 'exception', reason = :n WHERE id = :r"), {"r": p.run_id, "n": new.note})
            trace.add(c, p.run_id, p.step, p.visit, new.kind, task_id=new.id, role_id=role_id, note=new.note, due_at=new.due_at)

    @step
    def open_approval(self, new: NewApproval) -> None:
        program, p = current(self.engine).program, new.place
        with self.engine.begin() as c:
            requester = c.execute(sa.text("SELECT requester FROM runtime.workflow_run WHERE id = :r"), {"r": p.run_id}).scalar_one()
            if not all(people.eligible(c, program, level, p.org_unit_id, people.asking(c, p.run_id)) for level in new.levels):
                raise Refused(people.nobody(program, new.levels))
            if c.execute(sa.text(
                    "INSERT INTO runtime.approval (id, run_id, step, visit, attempt, levels, requested_by, due_at, can_return) "
                    "VALUES (:i, :r, :s, :v, :a, CAST(:l AS jsonb), :by, :d, :back) ON CONFLICT (id) DO NOTHING RETURNING id"),
                    {"i": new.id, "r": p.run_id, "s": p.step, "v": p.visit, "a": p.attempt, "l": trace.as_json(new.levels), "by": requester,
                     "d": new.due_at, "back": new.can_return}).first():
                trace.add(c, p.run_id, p.step, p.visit, "approval", approval_id=new.id, levels=new.levels, due_at=new.due_at)

    @step
    def open_wait(self, new: NewWait) -> Outcome | None:
        """Bắt đầu chờ một sự kiện. Sự kiện có thể đã tới trước, từ lúc hồ sơ bắt đầu; sự kiện một bước khác đã nhận thì không tính lại."""
        p = new.place
        with self.engine.begin() as c:
            waits.lock_event(c, new.event)
            c.execute(sa.text(
                "INSERT INTO runtime.event_wait (id, run_id, step, visit, attempt, name, module_instance_id, match, event_id) "
                "VALUES (:i, :r, :s, :v, :a, :n, :m, CAST(:match AS jsonb), (SELECT e.id FROM runtime.event e, runtime.workflow_run w "
                "WHERE w.id = :r AND e.name = :n AND e.module_instance_id = :m AND e.payload @> CAST(:match AS jsonb) "
                "AND e.received_at >= w.started_at AND NOT EXISTS (SELECT 1 FROM runtime.event_wait o WHERE o.run_id = :r AND o.event_id = e.id) ORDER BY e.at LIMIT 1)) ON CONFLICT (id) DO NOTHING"),
                {"i": new.id, "r": p.run_id, "s": p.step, "v": p.visit, "a": p.attempt, "n": new.event, "m": new.module_instance_id,
                 "match": trace.as_json(new.match)})
            return waits.look(c, waits.EVENT, new.id)

    @step
    def look(self, kind: str, row_id: str, close: str | None) -> Outcome | None:
        with self.engine.begin() as c:
            return waits.look(c, kind, row_id, close)

    # ---- nhắn tin

    @step
    def remind(self, kind: str, row_id: str, notice_id: str) -> None:
        """Nhắc những người đang giữ được việc này, tính tại lúc nhắc."""
        program = current(self.engine).program
        with self.engine.begin() as c:
            row = c.execute(sa.text(f"SELECT t.*, w.workflow_id, w.org_unit_id AS run_unit FROM runtime.{waits.TASK if kind == waits.TASK else waits.APPROVAL} t "
                                    "JOIN runtime.workflow_run w ON w.id = t.run_id WHERE t.id = :i"), {"i": row_id}).mappings().one()
            if row["status"] != "open":
                return
            if kind == waits.TASK:
                who = people.holders(c, program, row["role_id"], row["at"], row["org_unit_id"], people.world_of_run(c, row["run_id"]))
            else:
                who = people.eligible(c, program, row["levels"][row["level"]], row["run_unit"], people.asking(c, row["run_id"]) | {row["requested_by"]})
            name = program.workflows.get(row["workflow_id"], {}).get("name", row["workflow_id"])
            self._send(c, notice_id, str(row["run_id"]), who, None, f"Nhắc việc: “{name}” đang chờ bạn, hạn {row['due_at'].astimezone(LOCAL):%H:%M ngày %d/%m}.")

    @step
    def notify(self, notice_id: str, place: Place, user_id: str | None, role: dict | None, customer_id: str | None, text: str) -> None:
        program = current(self.engine).program
        with self.engine.begin() as c:
            who = [user_id] if user_id else people.holders(c, program, role["role_id"], role["at"], place.org_unit_id, people.world_of_run(c, place.run_id)) if role else []
            self._send(c, notice_id, place.run_id, who, customer_id, text)
            trace.add(c, place.run_id, place.step, place.visit, "notice", to=who, customer_id=customer_id, text=text)

    @staticmethod
    def _send(c: sa.Connection, notice_id: str, run_id: str, users: list[str], customer_id: str | None, text: str) -> None:
        for to_user, to_customer in [*((u, None) for u in users), *([(None, customer_id)] if customer_id else [])]:
            c.execute(sa.text("INSERT INTO runtime.notice (id, run_id, to_user, to_customer, text) VALUES (:i, :r, :u, :c, :t) ON CONFLICT (id) DO NOTHING"),
                      {"i": uuid.uuid5(uuid.UUID(notice_id), to_user or to_customer), "r": run_id, "u": to_user, "c": to_customer, "t": text})


def caller(place: Place, user_id: str | None) -> Caller:
    return Caller(user_id, place.org_unit_id, place.run_id, place.step, place.visit, place.attempt)
