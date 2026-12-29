"""Cửa duy nhất cho màn hình: bắt đầu hồ sơ, làm việc được giao, duyệt, gỡ hồ sơ kẹt, nhận sự kiện.

Mọi lần bấm được ghi xong vào CSDL rồi mới nhắc luồng. Luồng hay worker đang tắt thì người dùng vẫn bấm được: worker
quét lại những dòng luồng chưa đọc (`sweep`).
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from core.compiler import Program
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError

from . import forms, people, trace, waits
from .explain import TraceLine, explain
from .releases import at, current
from .workflow import BusinessRun, RunInput, subflows_of

TASK_QUEUE = "engine"
TAKEN = "Đã có người xử lý"
log = logging.getLogger(__name__)


class NotAllowed(Exception):
    """Không làm được, với câu tiếng Việt để hiện cho người bấm."""


class Desk:
    def __init__(self, engine: sa.Engine, client: Client, task_queue: str = TASK_QUEUE):
        self.engine, self.client, self.task_queue = engine, client, task_queue

    # ---- hồ sơ

    async def start(self, workflow_id: str, user_id: str, org_unit_id: str, data: dict, request_id: str) -> str:
        run_id = await asyncio.to_thread(self._start, workflow_id, user_id, org_unit_id, data, request_id)
        await self.launch(run_id)
        return run_id

    def _start(self, workflow_id: str, user_id: str, org_unit_id: str, data: dict, request_id: str) -> str:
        release = current(self.engine)
        program = release.program
        workflow = program.workflows.get(workflow_id)
        if workflow is None or "manual" not in workflow["start"]:
            raise NotAllowed("Luồng này không bắt đầu bằng tay được")
        if org_unit_id not in program.doc["org_units"]:
            raise NotAllowed("Không có đơn vị này")
        with self.engine.begin() as c:
            if not people.may_start(c, program, user_id, workflow_id, org_unit_id):
                raise NotAllowed(f"Bạn không có quyền bắt đầu “{workflow['name']}” ở đơn vị này")
            if why := forms.problem(workflow["start"]["manual"].get("input", {}), data):
                raise NotAllowed(why)
            run_id = c.execute(sa.text(
                "INSERT INTO runtime.workflow_run (id, request_id, workflow_id, release_seq, org_unit_id, requester, input, status) "
                "VALUES (:i, :q, :w, :s, :o, :u, CAST(:d AS jsonb), 'starting') ON CONFLICT (request_id) DO NOTHING RETURNING id"),
                {"i": uuid.uuid4(), "q": request_id, "w": workflow_id, "s": release.seq, "o": org_unit_id, "u": user_id, "d": trace.as_json(data)}).scalar()
            if run_id:
                trace.add(c, run_id, None, None, "start", by=user_id, name=workflow["name"], release=release.seq)
                trace.audit(c, user_id, "run.start", run_id=run_id, workflow_id=workflow_id)
                return str(run_id)
        with self.engine.connect() as c:  # bấm lần hai: trả lại hồ sơ của lần một
            old = c.execute(sa.text("SELECT id, workflow_id, requester FROM runtime.workflow_run WHERE request_id = :q"), {"q": request_id}).mappings().one()
        if (old["workflow_id"], old["requester"]) != (workflow_id, user_id):
            raise NotAllowed("Mã yêu cầu này đã dùng cho một hồ sơ khác")
        return str(old["id"])

    async def cancel(self, run_id: str, user_id: str, reason: str) -> None:
        await asyncio.to_thread(self._cancel, run_id, user_id, reason)
        await self._signal(run_id, BusinessRun.request_cancel)

    def _cancel(self, run_id: str, user_id: str, reason: str) -> None:
        _need_reason(reason)
        with self.engine.begin() as c:
            run = self._run(c, run_id)
            rules = at(self.engine, run["release_seq"]).program.workflows[run["workflow_id"]].get("cancel_by", [])
            if user_id not in {self._performer(c, run, who) for who in rules} and not self._owner(c, user_id, run):
                raise NotAllowed("Bạn không có quyền hủy hồ sơ này")
            self._mark_cancel(c, run_id, user_id, reason)
            trace.add(c, run_id, None, None, "cancel", by=user_id, reason=reason)
            trace.audit(c, user_id, "run.cancel", run_id=run_id, reason=reason)

    @staticmethod
    def _performer(c: sa.Connection, run: sa.RowMapping, who: str) -> str | None:
        kind, _, step = who.partition(":")
        if kind == "requester":
            return run["requester"]
        sql = {"performer": "SELECT done_by FROM runtime.task WHERE run_id = :r AND step = :s AND kind = 'human' AND status = 'done' ORDER BY visit DESC, attempt DESC LIMIT 1",
               "approver": "SELECT decisions -> -1 ->> 'by' FROM runtime.approval WHERE run_id = :r AND step = :s AND status = 'approved' ORDER BY visit DESC, attempt DESC LIMIT 1"}
        return c.execute(sa.text(sql[kind]), {"r": run["id"], "s": step}).scalar() if kind in sql else None

    @staticmethod
    def _mark_cancel(c: sa.Connection, run_id: str, user_id: str, reason: str) -> None:
        c.execute(sa.text("UPDATE runtime.workflow_run SET cancel_by = coalesce(cancel_by, :u), cancel_reason = coalesce(cancel_reason, :n) WHERE id = :r"),
                  {"r": run_id, "u": user_id, "n": reason})

    async def explain(self, run_id: str) -> list[TraceLine]:
        return await asyncio.to_thread(explain, self.engine, run_id)

    # ---- việc được giao

    async def complete_task(self, task_id: str, user_id: str, data: dict) -> None:
        await self._poke(await asyncio.to_thread(self._complete, task_id, user_id, data), task_id)

    def _complete(self, task_id: str, user_id: str, data: dict) -> str:
        with self.engine.begin() as c:
            row = _locked(c, waits.TASK, task_id)
            program = current(self.engine).program
            if row["kind"] == "stuck" or not people.holds(c, program, user_id, row["role_id"], row["at"], row["org_unit_id"]):
                raise NotAllowed("Việc này không giao cho bạn")
            _still_open(row)
            if why := forms.problem(row["fields"], data):
                raise NotAllowed(why)
            # Việc hoàn tác không có luồng nào chờ, nên coi như đã đọc luôn.
            c.execute(sa.text("UPDATE runtime.task SET status = 'done', done_by = :u, data = CAST(:d AS jsonb), "
                              "seen_at = CASE WHEN kind = 'undo' THEN now() END WHERE id = :i"), {"i": task_id, "u": user_id, "d": trace.as_json(data)})
            trace.add(c, row["run_id"], row["step"], row["visit"], "done", by=user_id, data=data)
            trace.audit(c, user_id, "task.done", run_id=row["run_id"], task_id=task_id, data=data)
        return str(row["run_id"])

    async def decide(self, approval_id: str, user_id: str, decision: str, reason: str | None = None) -> None:
        run_id, settled = await asyncio.to_thread(self._decide, approval_id, user_id, decision, reason)
        if settled:
            await self._poke(run_id, approval_id)

    def _decide(self, approval_id: str, user_id: str, decision: str, reason: str | None) -> tuple[str, bool]:
        if decision not in ("approved", "rejected", "returned"):
            raise NotAllowed("Chỉ có duyệt, từ chối hoặc trả lại")
        with self.engine.begin() as c:
            row = _locked(c, waits.APPROVAL, approval_id)
            run = c.execute(sa.text("SELECT * FROM runtime.workflow_run WHERE id = :r"), {"r": row["run_id"]}).mappings().one()
            level, asking = row["levels"][row["level"]], {row["requested_by"], run["requester"]}
            _still_open(row)
            if user_id not in people.eligible(c, current(self.engine).program, level, run["org_unit_id"], asking):
                raise NotAllowed("Người yêu cầu không được tự duyệt" if user_id in asking else "Hồ sơ này không chờ bạn duyệt")
            if decision == "returned" and not row["can_return"]:
                raise NotAllowed("Bước này không cho trả lại để sửa")
            if decision != "approved" or row["rule_id"]:  # cho qua một quy tắc cứng cũng phải nói vì sao
                _need_reason(reason)
            last = decision != "approved" or row["level"] + 1 == len(row["levels"])
            said = {"by": user_id, "decision": decision, "reason": reason, "level": row["level"], "at": datetime.now().astimezone().isoformat()}
            c.execute(sa.text("UPDATE runtime.approval SET decisions = decisions || CAST(:d AS jsonb), status = :s, level = level + :up WHERE id = :i"),
                      {"i": approval_id, "d": trace.as_json([said]), "s": decision if last else "open", "up": 0 if last else 1})
            trace.add(c, run["id"], row["step"], row["visit"], "decision", by=user_id, decision=decision, reason=reason, own=user_id in asking)
            trace.audit(c, user_id, f"approval.{decision}", run_id=run["id"], approval_id=approval_id, reason=reason, own=user_id in asking)
        return str(run["id"]), last

    async def resolve(self, run_id: str, user_id: str, action: str, reason: str, data: dict | None = None, source_checked: bool = False) -> None:
        """Chủ gỡ một hồ sơ kẹt: thử lại, bỏ qua bước (kèm dữ liệu bước sau cần), hoặc hủy."""
        await self._poke(run_id, await asyncio.to_thread(self._resolve, run_id, user_id, action, reason, data or {}, source_checked))

    def _resolve(self, run_id: str, user_id: str, action: str, reason: str, data: dict, source_checked: bool) -> str:
        if action not in ("retry", "skip", "cancel"):
            raise NotAllowed("Chỉ có thử lại, bỏ qua hoặc hủy")
        with self.engine.begin() as c:
            run = self._run(c, run_id)
            if not self._owner(c, user_id, run):
                raise NotAllowed("Chỉ chủ doanh nghiệp xử lý được hồ sơ bị kẹt")
            _need_reason(reason)
            task = c.execute(sa.text("SELECT * FROM runtime.task WHERE run_id = :r AND kind = 'stuck' AND status = 'open' ORDER BY created_at LIMIT 1 FOR UPDATE"),
                             {"r": run_id}).mappings().first()
            if task is None:
                raise NotAllowed("Hồ sơ này không bị kẹt, hoặc đã có người xử lý")
            needs = task["fields"]["needs"]
            if action == "skip" and needs is None:
                raise NotAllowed("Bước này không bỏ qua được, hãy thử lại hoặc hủy")
            if action == "skip" and (missing := [k for k in needs if k not in data]):
                raise NotAllowed(f"Muốn bỏ qua thì phải nhập {', '.join(missing)}, vì bước sau cần")
            if action == "retry" and not source_checked and c.execute(sa.text(
                    "SELECT 1 FROM runtime.tool_call WHERE run_id = :r AND step = :s AND visit = :v AND status = 'unknown'"),
                    {"r": run_id, "s": task["step"], "v": task["visit"]}).first():
                raise NotAllowed("Phần mềm nguồn có thể đã ghi rồi. Hãy xem ở nguồn, chắc chắn chưa có thì xác nhận rồi mới thử lại")
            if action == "cancel":
                self._mark_cancel(c, run_id, user_id, reason)
            said = {"action": action, "reason": reason, "data": data}
            c.execute(sa.text("UPDATE runtime.task SET status = 'done', done_by = :u, data = CAST(:d AS jsonb) WHERE id = :i"),
                      {"i": task["id"], "u": user_id, "d": trace.as_json(said)})
            trace.add(c, run_id, task["step"], task["visit"], "resolved", by=user_id, source_checked=source_checked, **said)
            trace.audit(c, user_id, f"run.{action}", run_id=run_id, step=task["step"], source_checked=source_checked, reason=reason, data=data)
        return str(task["id"])

    def _run(self, c: sa.Connection, run_id: str) -> sa.RowMapping:
        """Hồ sơ chưa kết thúc, đã khóa dòng."""
        run = c.execute(sa.text("SELECT * FROM runtime.workflow_run WHERE id = :r FOR UPDATE"), {"r": _uuid(run_id)}).mappings().first()
        if run is None:
            raise NotAllowed("Không tìm thấy hồ sơ này")
        if run["ended_at"]:
            raise NotAllowed("Hồ sơ này đã kết thúc")
        return run

    def _owner(self, c: sa.Connection, user_id: str, run: sa.RowMapping) -> bool:
        return people.is_owner(c, current(self.engine).program, user_id, run["org_unit_id"])

    # ---- sự kiện từ phần mềm nguồn

    async def receive_event(self, id: str, name: str, module_instance_id: str, payload: dict, at: datetime) -> None:
        """Nhận trùng thì bỏ qua: `id` do bên phát đặt."""
        for run_id, wait_id in await asyncio.to_thread(self._receive, id, name, module_instance_id, payload, at):
            await self._poke(run_id, wait_id)

    def _receive(self, id: str, name: str, module_instance_id: str, payload: dict, at: datetime) -> list[tuple[str, str]]:
        with self.engine.begin() as c:
            waits.lock_event(c, name)
            said = {"i": id, "n": name, "m": module_instance_id, "p": trace.as_json(payload)}
            if not c.execute(sa.text("INSERT INTO runtime.event (id, name, module_instance_id, payload, at) VALUES (:i, :n, :m, CAST(:p AS jsonb), :at) "
                                     "ON CONFLICT (id) DO NOTHING RETURNING id"), {**said, "at": at}).first():
                return []
            woken = c.execute(sa.text("UPDATE runtime.event_wait SET event_id = :i WHERE name = :n AND module_instance_id = :m AND event_id IS NULL "
                                      "AND seen_at IS NULL AND CAST(:p AS jsonb) @> match RETURNING run_id, id, step, visit"), said).all()
            for run_id, _, step, visit in woken:
                trace.add(c, run_id, step, visit, "event", name=name, event_id=id, payload=payload)
        return [(str(r[0]), str(r[1])) for r in woken]

    # ---- nhắc luồng

    async def launch(self, run_id: str) -> None:
        """Bắt đầu luồng Temporal của hồ sơ. Gọi lại bao nhiêu lần cũng chỉ có một."""
        given = await asyncio.to_thread(self._run_input, run_id)
        try:
            await self.client.start_workflow(BusinessRun.run, given, id=f"run-{run_id}", task_queue=self.task_queue,
                                             id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
        except WorkflowAlreadyStartedError:
            pass
        except RPCError as e:
            log.warning("chưa khởi động được hồ sơ %s, sẽ thử lại: %s", run_id, e)

    def _run_input(self, run_id: str) -> RunInput:
        with self.engine.connect() as c:
            run = c.execute(sa.text("SELECT * FROM runtime.workflow_run WHERE id = :r"), {"r": run_id}).mappings().one()
        program: Program = at(self.engine, run["release_seq"]).program
        return RunInput(run_id=str(run["id"]), definition=program.workflows[run["workflow_id"]], subflows=subflows_of(program.workflows, run["workflow_id"]),
                        release_seq=run["release_seq"], params=program.params, working_time=program.doc["business"].get("working_time"),
                        start=run["input"], requester=run["requester"], org_unit_id=run["org_unit_id"])

    async def _poke(self, run_id: str, row_id: str) -> None:
        await self._signal(run_id, BusinessRun.poke, row_id)

    async def _signal(self, run_id: str, signal: Callable, *args: Any) -> None:
        try:
            await self.client.get_workflow_handle(f"run-{run_id}").signal(signal, args=args)
        except RPCError as e:
            log.warning("chưa nhắc được hồ sơ %s, sẽ nhắc lại: %s", run_id, e)

    async def sweep(self, older_than: float = 60) -> None:
        """Nhắc lại những gì luồng chưa đọc. Nhắc thừa thì không sao."""
        starting, unseen, cancelling = await asyncio.to_thread(self._unseen, older_than)
        for run_id in starting:
            await self.launch(run_id)
        for run_id, row_id in unseen:
            await self._poke(run_id, row_id)
        for run_id in cancelling:
            await self._signal(run_id, BusinessRun.request_cancel)

    def _unseen(self, older_than: float) -> tuple[list[str], list[tuple[str, str]], list[str]]:
        with self.engine.connect() as c:
            starting = c.execute(sa.text("SELECT id::text FROM runtime.workflow_run WHERE status = 'starting' AND started_at < now() - make_interval(secs => :s)"),
                                 {"s": older_than}).scalars().all()
            unseen = c.execute(sa.text(
                "SELECT x.run_id::text, x.id::text FROM ("
                "SELECT run_id, id FROM runtime.task WHERE status <> 'open' AND seen_at IS NULL "
                "UNION ALL SELECT run_id, id FROM runtime.approval WHERE status <> 'open' AND seen_at IS NULL "
                "UNION ALL SELECT run_id, id FROM runtime.event_wait WHERE event_id IS NOT NULL AND seen_at IS NULL"
                ") x JOIN runtime.workflow_run w ON w.id = x.run_id WHERE w.ended_at IS NULL")).all()
            cancelling = c.execute(sa.text("SELECT id::text FROM runtime.workflow_run WHERE cancel_by IS NOT NULL AND ended_at IS NULL")).scalars().all()
        return list(starting), [tuple(r) for r in unseen], list(cancelling)


def _uuid(text: str) -> str:
    try:
        return str(uuid.UUID(str(text)))
    except ValueError:
        raise NotAllowed("Không tìm thấy hồ sơ này") from None


def _locked(c: sa.Connection, kind: str, row_id: str) -> sa.RowMapping:
    row = c.execute(sa.text(f"SELECT *, due_at < now() AS late FROM runtime.{kind} WHERE id = :i FOR UPDATE"), {"i": _uuid(row_id)}).mappings().first()
    if row is None:
        raise NotAllowed("Không tìm thấy hồ sơ này")
    return row


def _still_open(row: sa.RowMapping) -> None:
    if row["status"] == "cancelled":
        raise NotAllowed("Hồ sơ đã bị hủy")
    if row["status"] == "expired" or row["status"] == "open" and row["late"]:
        raise NotAllowed("Đã quá hạn xử lý")
    if row["status"] != "open":
        raise NotAllowed(TAKEN)


def _need_reason(reason: str | None) -> None:
    if not (reason or "").strip():
        raise NotAllowed("Hãy ghi lý do")
