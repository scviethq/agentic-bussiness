"""Luồng Temporal: chạy `core.flow` với các việc chạm ra ngoài là activity.

Luồng không giữ quyết định nào của người. Có gì mới thì nó được nhắc bằng signal `poke`, rồi đọc kết quả ở CSDL.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError

with workflow.unsafe.imports_passed_through():
    from core.flow import FlowResult, Outcome, StepFailed, Visit, nested, run_flow
    from core.worktime import add_wait

    from .activities import HEARTBEAT_TIMEOUT, Activities, NewApproval, NewTask, NewWait, Place, caller
    from .gateway import Call
    from .waits import APPROVAL, EVENT, TASK

ONE_TRY = timedelta(minutes=2)
AGENT_TRY = timedelta(minutes=10)  # nhiều lượt hỏi model nối nhau
SOURCE_TRIES = 5  # hết lượt thì vào hàng ngoại lệ; việc với CSDL của mình thì thử mãi
MAX_DEPTH = 4
RESULTS = {"success": "done", "stopped": "stopped", "cancelled": "cancelled"}


@dataclass(frozen=True)
class RunInput:
    """Mọi thứ hồ sơ cần để chạy, chốt từ lúc bắt đầu. Bản phát hành sau không đổi được đường đi của nó."""

    run_id: str
    definition: dict
    subflows: dict
    release_seq: int
    params: dict
    working_time: dict | None
    start: dict
    requester: str
    org_unit_id: str
    # Thêm từ 0.5.0. Hồ sơ dở từ bản trước không có, nên giữ nguyên hạn và con số cũ.
    holidays: list[str] = field(default_factory=list)
    live: list[str] = field(default_factory=list)  # tham số phải hỏi lại trước mỗi bước dùng tới


@workflow.defn
class BusinessRun:
    def __init__(self) -> None:
        self.poked: set[str] = set()
        self.cancel = False

    @workflow.signal
    def poke(self, row_id: str) -> None:
        self.poked.add(row_id)

    @workflow.signal
    def request_cancel(self) -> None:
        self.cancel = True

    @workflow.run
    async def run(self, inp: RunInput) -> str:
        fx = TemporalEffects(self, inp)
        self.cancel |= await fx.act(Activities.begin, inp.run_id, must=True)
        r = await run_flow(inp.definition, inp.start, inp.params, inp.working_time, fx, fx.holidays, inp.live)
        await fx.act(Activities.finish, inp.run_id, RESULTS[r.result], r.end, must=True)
        return RESULTS[r.result]


class TemporalEffects:
    def __init__(self, run: BusinessRun, inp: RunInput):
        self.run, self.inp = run, inp
        self.holidays = frozenset(date.fromisoformat(d) for d in inp.holidays)
        self.by: dict[str, str | None] = {}  # bước giao việc hay duyệt → người đã làm
        self.undoing: set[str] = set()  # các bước đang được lùi: hồ sơ đã đóng nên bấm hủy không còn tác dụng
        self.asking = asyncio.Lock()  # nhiều luồng con cùng kẹt thì hỏi chủ từng việc một

    async def act(self, fn: Callable, *args: Any, tries: int = 0, must: bool = False, limit: timedelta = ONE_TRY) -> Any:
        """Chạy một activity. `must`: không có nó thì hồ sơ không đi đâu được, nên thử mãi kể cả khi mã có lỗi."""
        try:
            return await workflow.execute_activity_method(
                fn, args=args, start_to_close_timeout=limit, heartbeat_timeout=HEARTBEAT_TIMEOUT,
                retry_policy=RetryPolicy(initial_interval=timedelta(seconds=1), maximum_interval=timedelta(seconds=30), maximum_attempts=tries,
                                         non_retryable_error_types=[] if must else ["Bug"]))
        except ActivityError as e:
            why = e.cause
            if isinstance(why, ApplicationError) and why.type == "Refused":
                raise StepFailed(why.message) from e
            if isinstance(why, ApplicationError) and why.type in ("SourceDown", "ResultUnknown"):
                raise StepFailed(f"{why.message}, đã thử {tries} lần") from e
            raise StepFailed("Lỗi trong hệ thống, cần người vận hành xem nhật ký") from e

    def later(self, wait: str) -> datetime:
        return add_wait(workflow.now(), wait, self.inp.working_time, self.holidays)

    def place(self, v: Visit) -> Place:
        return Place(self.inp.run_id, self.inp.org_unit_id, v.step, v.n, v.attempt)

    def person(self, v: Visit, who: str) -> str | None:
        """Người đứng tên: system, requester, performer:<bước>, approver:<bước>. Bước nằm trong cùng luồng với v."""
        kind, _, name = who.partition(":")
        if not name:
            return self.inp.requester if kind == "requester" else None
        found = self.by.get(v.step.rpartition("/")[0] + ("/" if "/" in v.step else "") + name)
        if found is None:
            raise StepFailed(f"chưa biết ai đã làm bước {name} để đứng tên")
        return found

    async def settle(self, kind: str, row_id: str, until: datetime | None = None, remind_at: datetime | None = None, every: str | None = None, closing: bool = False) -> Outcome:
        """Chờ tới khi có kết quả, hết hạn, hoặc hồ sơ bị hủy. `closing`: đang đóng hồ sơ, chỉ chờ kết quả."""
        cancelled = lambda: self.run.cancel and not closing
        while True:
            limits = [t for t in (until, remind_at) if t]
            timeout = max(min(limits) - workflow.now(), timedelta(0)) if limits else None
            try:
                await workflow.wait_condition(lambda: row_id in self.run.poked or cancelled(), timeout=timeout)
            except TimeoutError:
                if until and workflow.now() >= until:
                    return await self.act(Activities.look, kind, row_id, "expired", must=True)
                with suppress(StepFailed):  # không nhắc được thì vẫn chờ tiếp
                    await self.act(Activities.remind, kind, row_id, str(workflow.uuid4()))
                remind_at = self.later(every) if every else None
                continue
            if cancelled():
                await self.act(Activities.look, kind, row_id, "cancelled", must=True)
                return Outcome("cancelled")
            self.run.poked.discard(row_id)
            if got := await self.act(Activities.look, kind, row_id, None, must=True):
                return got

    # ---- giao diện Effects

    def now(self) -> datetime:
        return workflow.now()

    def cancelled(self) -> bool:
        return self.run.cancel

    def key(self, v: Visit, line: int | None) -> str:
        return f"{self.inp.run_id}:{v.step}:{v.n}" + ("" if line is None else f":{line}")

    async def tool(self, v: Visit, step: dict, given: dict, line: int | None) -> Outcome:
        call = Call(step["tool"], step["module_instance_id"], given, self.key(v, line), caller(self.place(v), self.person(v, step["as"])))
        while True:
            got = await self.act(Activities.call_tool, call, tries=SOURCE_TRIES)
            if got.status == "unknown":
                raise StepFailed(got.reason)
            if got.status != "needs_approval":
                return Outcome(got.status, got.data, reason=got.reason, wrote=got.wrote)
            # Duyệt hay từ chối đều gọi lại đúng lệnh này; cổng tool đọc quyết định và trả lời.
            if (await self.settle(APPROVAL, got.approval_id, got.due_at)).name == "cancelled":
                return Outcome("cancelled")

    async def params(self, v: Visit) -> dict:
        return await self.act(Activities.fresh_params, self.inp.run_id, self.inp.release_seq, self.inp.live)

    async def rule(self, v: Visit, step: dict, given: dict) -> dict:
        return await self.act(Activities.ask_rule, self.place(v), step["rule_id"], given, self.inp.release_seq, tries=SOURCE_TRIES)

    async def agent(self, v: Visit, step: dict, given: dict) -> dict:
        return await self.act(Activities.run_agent, self.place(v), step["agent_id"], given, step["output"], tries=2, limit=AGENT_TRY)

    async def human_task(self, v: Visit, step: dict, until: datetime, note: str | None) -> Outcome:
        row_id = str(workflow.uuid4())
        await self.act(Activities.open_task, NewTask(row_id, self.place(v), "human", step["role_id"], step.get("at", "unit"), step.get("output", {}), note, until))
        remind = self.later(step["remind_after"]) if "remind_after" in step else None
        got = await self.settle(TASK, row_id, until, remind)
        self.by[v.step] = got.by
        return got

    async def approval(self, v: Visit, step: dict, levels: list, until: datetime) -> Outcome:
        row_id, every = str(workflow.uuid4()), step.get("remind_every")
        await self.act(Activities.open_approval, NewApproval(row_id, self.place(v), levels, until, "return_to" in step))
        got = await self.settle(APPROVAL, row_id, until, self.later(every) if every else None, every)
        self.by[v.step] = got.by
        return got

    async def wait_event(self, v: Visit, step: dict, match: dict, until: datetime) -> Outcome:
        row_id = str(workflow.uuid4())
        early = await self.act(Activities.open_wait, NewWait(row_id, self.place(v), step["event"], step["module_instance_id"], match))
        return early or await self.settle(EVENT, row_id, until)

    async def timer(self, v: Visit, until: datetime) -> Outcome:
        try:
            await workflow.wait_condition(lambda: self.run.cancel, timeout=max(until - workflow.now(), timedelta(0)))
        except TimeoutError:
            return Outcome("done")
        return Outcome("cancelled")

    async def notify(self, v: Visit, step: dict, to: Any, text: str) -> None:
        user = self.person(v, to) if isinstance(to, str) else None
        role = to if isinstance(to, dict) and "role_id" in to else None
        customer = to.get("customer_id") if isinstance(to, dict) else None
        await self.act(Activities.notify, str(workflow.uuid4()), self.place(v), user, role, customer, text)

    async def subflow(self, v: Visit, step: dict, given: dict) -> FlowResult:
        if v.step.count("/") >= MAX_DEPTH:
            raise StepFailed("luồng gọi luồng con quá nhiều tầng")
        return await run_flow(self.inp.subflows[step["workflow_id"]], given, self.inp.params, self.inp.working_time,
                              nested(self, v), self.holidays, self.inp.live)

    async def stuck(self, v: Visit, reason: str, needs: list[str] | None) -> Outcome:
        closing, row_id = v.step in self.undoing, str(workflow.uuid4())
        async with self.asking:
            if self.run.cancel and not closing:
                return Outcome("cancel")
            await self.act(Activities.open_task, NewTask(row_id, self.place(v), "stuck", fields={"needs": needs}, note=reason), must=True)
            got = await self.settle(TASK, row_id, closing=closing)
        if got.name in ("cancel", "cancelled"):
            self.run.cancel = True
            return Outcome("cancel", by=got.by, reason=got.reason)
        if got.name == "retry":
            await self.act(Activities.allow_again, self.inp.run_id, v.step, v.n, closing, must=True)
        else:
            self.by[v.step] = got.by
        return got

    async def undo(self, v: Visit, step: dict, given: dict, line: int | None, sure: bool) -> None:
        self.undoing.add(v.step)
        how, module, who = step["undo"], step["module_instance_id"], caller(self.place(v), None)
        if not sure:
            found = await self.act(Activities.find_written, Call(step["tool"], module, {}, self.key(v, line), who), tries=SOURCE_TRIES)
            if found is None:
                return
            given = {**given, **found}
        if isinstance(how, dict):
            await self.act(Activities.open_task, NewTask(str(workflow.uuid4()), self.place(v), "undo", how["role_id"], fields={}, note=how["instruction"]))
            return
        call = Call(how, module, given, self.key(v, line) + ":undo", who)
        got = await self.act(Activities.undo_with_tool, call, tries=SOURCE_TRIES)
        if got.status != "ok":
            raise StepFailed(got.reason or "phần mềm nguồn không cho lùi")


def subflows_of(workflows: dict, workflow_id: str) -> dict:
    """Mọi luồng con mà luồng này có thể gọi tới, trực tiếp hay qua luồng con khác."""
    found: dict = {}
    todo = [workflow_id]
    while todo:
        for step in workflows[todo.pop()]["steps"].values():
            if step["type"] == "subflow" and (child := step["workflow_id"]) not in found:
                found[child] = workflows[child]
                todo.append(child)
    return found
