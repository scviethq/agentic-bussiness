"""Bộ thông dịch luồng.

`run_flow` đi theo sơ đồ, còn mọi việc chạm ra ngoài thì hỏi `Effects`. Temporal chạy lại hàm này từ đầu để khôi phục
trạng thái, nên ở đây không đọc đồng hồ, không có số ngẫu nhiên, và chỉ chờ bằng asyncio.
"""

from __future__ import annotations

import asyncio
import re
from collections import Counter
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any, Protocol

from .params import used
from .refs import MissingValue, resolve
from .rules import NoRule
from .worktime import add_wait

MAX_LINES = 200
#: Người xử lý chọn bỏ qua một bước loại này thì luồng đi tiếp như thể có kết quả tương ứng.
SKIPPED_AS = {"human_task": "done", "wait_event": "received"}


@dataclass(frozen=True)
class Visit:
    step: str
    n: int  # tăng khi luồng quay lại bước này
    attempt: int = 1  # tăng khi người ta bấm thử lại


@dataclass(frozen=True)
class Outcome:
    name: str
    data: dict = field(default_factory=dict)
    by: str | None = None
    reason: str | None = None
    wrote: bool = True  # tool ghi chạy xong mà không ghi gì, như hết hàng để giữ, thì không có gì để lùi


@dataclass(frozen=True)
class Written:
    """Một lệnh ghi có thể phải lùi. `sure` sai là lệnh hỏng giữa chừng: không rõ nguồn đã ghi chưa, lúc lùi phải tìm lại."""

    v: Visit
    step: dict
    given: dict
    line: int | None
    sure: bool = True


@dataclass(frozen=True)
class FlowResult:
    end: str  # tên điểm kết thúc; bị hủy ở một điểm ngoại lệ thì là điểm đó, bị hủy chỗ khác thì trống
    result: str  # success, stopped, cancelled
    visits: list[Visit]
    written: list[Written] = field(default_factory=list)  # lệnh ghi còn nguyên, để luồng cha lùi khi cần


class StepFailed(Exception):
    """Bước không đi tiếp được; hồ sơ vào hàng ngoại lệ với lý do này."""


class Cancelled(Exception):
    pass


class Effects(Protocol):
    """Những gì bộ thông dịch cần từ bên ngoài. Bước nào không làm được thì raise `StepFailed`."""

    def now(self) -> datetime: ...

    def cancelled(self) -> bool:
        """Hồ sơ đã bị hủy. Đúng cả sau khi `stuck` trả `cancel`, để các nhánh khác thôi chờ."""

    async def params(self, v: Visit) -> dict:
        """Giá trị lúc này của các tham số áp dụng ngay (`live`)."""

    async def tool(self, v: Visit, step: dict, given: dict, line: int | None) -> Outcome:
        """ok, blocked, cancelled"""

    async def rule(self, v: Visit, step: dict, given: dict) -> dict: ...

    async def human_task(self, v: Visit, step: dict, until: datetime, note: str | None) -> Outcome:
        """done, expired, cancelled"""

    async def approval(self, v: Visit, step: dict, levels: list, until: datetime) -> Outcome:
        """approved, rejected, expired, returned, cancelled"""

    async def wait_event(self, v: Visit, step: dict, match: dict, until: datetime) -> Outcome:
        """received, expired, cancelled"""

    async def timer(self, v: Visit, until: datetime) -> Outcome:
        """done, cancelled"""

    async def agent(self, v: Visit, step: dict, given: dict) -> dict: ...

    async def notify(self, v: Visit, step: dict, to: Any, text: str) -> None: ...

    async def subflow(self, v: Visit, step: dict, given: dict) -> FlowResult:
        """Chạy trọn luồng con. Dùng `nested` để các bước của nó mang tên riêng."""

    async def stuck(self, v: Visit, reason: str, needs: list[str] | None) -> Outcome:
        """Chờ người xử lý: retry, skip, cancel. `needs` là các trường phải kèm khi bỏ qua; None là không bỏ qua được."""

    async def undo(self, v: Visit, step: dict, given: dict, line: int | None, sure: bool) -> None:
        """Lùi một lệnh ghi theo `step["undo"]`. Không `sure` thì tìm ở nguồn trước; nguồn không có thì không làm gì."""


class nested:
    """Cùng những việc đó, cho một luồng con: tên bước thêm đầu `<bước gọi>.<lần>/`."""

    def __init__(self, fx: Effects, v: Visit):
        self._fx, self._prefix = fx, f"{v.step}.{v.n}/"

    def __getattr__(self, name: str) -> Any:
        do = getattr(self._fx, name)
        return do if name in ("now", "cancelled") else lambda v, *args: do(replace(v, step=self._prefix + v.step), *args)


async def run_flow(definition: dict, start: dict, params: dict, working_time: dict | None, fx: Effects,
                   holidays: Collection[date] = (), live: Collection[str] = ()) -> FlowResult:
    """`live`: tham số áp dụng ngay cho cả hồ sơ đang dở, nên hỏi lại trước mỗi bước dùng tới nó."""
    return await _Run(definition, start, params, working_time, fx, holidays, live).go()


def needed_fields(definition: dict, name: str) -> set[str]:
    """Các trường của bước này mà bước sau, hoặc chỗ rẽ nhánh, sẽ đọc. Bỏ qua bước thì phải kèm đủ."""
    text = [s for step in definition["steps"].values() for s in _strings(step)]
    out = {s.split(".")[1] for s in text if s.startswith(f"${name}.")}
    nxt = definition["steps"][name].get("next")
    return out | ({nxt["field"]} if isinstance(nxt, dict) else set())


def _strings(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        node = list(node.values())
    if isinstance(node, list):
        for x in node:
            yield from _strings(x)
    elif isinstance(node, str):
        yield node


def _say(value: Any) -> str:
    """Giá trị viết trong thông báo: số có dấu chấm hàng nghìn, trống thì để trống."""
    if value is None:
        return ""
    return f"{value:,}".replace(",", ".") if isinstance(value, int) and not isinstance(value, bool) else str(value)


class _Run:
    def __init__(self, definition, start, params, working_time, fx, holidays=(), live=()):
        self.holidays, self.live = holidays, set(live)
        self.steps, self.ends, self.first = definition["steps"], definition["ends"], definition["first"]
        self.definition, self.working_time, self.fx = definition, working_time, fx
        declared = definition.get("start", {}).get("manual", {}).get("input", {})
        self.scope: dict[str, Any] = {"start": {**dict.fromkeys(declared), **start}, "params": params}  # ô không nhập là trống
        self.visits: list[Visit] = []
        self.counts: Counter[str] = Counter()
        self.rounds: Counter[str] = Counter()  # số lần mỗi bước duyệt đã trả lại
        self.notes: dict[str, str | None] = {}  # lời nhắn của người duyệt cho bước phải sửa
        self.written: dict[tuple, Written] = {}  # các lệnh ghi lùi được, theo thứ tự đã làm
        self.why: dict[str, str] = {}  # vì sao bước rẽ sang nhánh không mong muốn
        self.stopped_at = ""  # điểm ngoại lệ đang chờ người xử lý
        self.asking = asyncio.Lock()  # hai nhánh cùng kẹt thì hỏi người từng việc một

    async def go(self) -> FlowResult:
        try:
            end = await self.walk(self.first, None)
            result, undo = self.ends[end]["result"], self.ends[end].get("undo", False)
        except Cancelled:
            end, result, undo = self.stopped_at, "cancelled", True
        if undo:
            await self.undo_all()
        return FlowResult(end, result, self.visits, [] if undo else list(self.written.values()))

    async def walk(self, name: str, join: str | None) -> str:
        """Đi tới một điểm kết thúc, hoặc tới điểm gộp của nhánh."""
        while name != join and name not in self.ends:
            if self.fx.cancelled():
                raise Cancelled
            name = await self.visit(name)
        return name

    async def visit(self, name: str) -> str:
        """Làm một bước, kể cả những lần người ta bấm thử lại. Trả bước kế tiếp."""
        step = self.steps[name]
        self.counts[name] += 1
        attempt = 1
        while True:
            v = Visit(name, self.counts[name], attempt)
            self.visits.append(v)
            self.why.pop(name, None)
            choice = None
            while choice is None or choice.name == "skip":
                try:
                    if self.live & used(step):
                        self.scope["params"] = {**self.scope["params"], **await self.fx.params(v)}
                    to = self.skip(name, step, choice) if choice else await getattr(self, f"do_{step['type']}")(v, step)
                    if self.ends.get(to, {}).get("result") != "exception":
                        if choice:
                            self.trust(v, step, choice.data)
                        return to
                    self.stopped_at = to
                    reason = self.stop_reason(name, to)
                except (StepFailed, MissingValue, NoRule) as e:
                    reason = str(e)
                choice = await self.ask(v, step, reason)
                self.stopped_at = ""
            attempt += 1

    def stop_reason(self, name: str, end: str) -> str:
        said, why = self.ends[end].get("message"), self.why.get(name)
        return f"{said} ({why})" if said and why else said or why or f"luồng dừng ở điểm “{end}”, cần người xem"

    async def ask(self, v: Visit, step: dict, reason: str) -> Outcome:
        """Chờ người chọn thử lại hay bỏ qua. Chọn bỏ qua mà không đủ điều kiện thì hỏi lại."""
        needs = None if step["type"] in ("approval", "parallel") else sorted(needed_fields(self.definition, v.step))
        async with self.asking:
            while True:
                if self.fx.cancelled():
                    raise Cancelled
                choice = await self.fx.stuck(v, f"{step.get('name', v.step)}: {reason}", needs)
                if choice.name == "cancel":
                    raise Cancelled
                if choice.name == "retry":
                    return choice
                if needs is None:
                    reason = "bước này không bỏ qua được, hãy thử lại hoặc hủy"
                elif missing := [k for k in needs if k not in choice.data]:
                    reason = f"muốn bỏ qua thì phải nhập {', '.join(missing)}, vì bước sau cần"
                else:
                    return choice

    def skip(self, name: str, step: dict, choice: Outcome) -> str:
        self.scope[name] = {**dict.fromkeys(step.get("output", {})), **choice.data}
        return step["on"][SKIPPED_AS[step["type"]]] if "on" in step else self.route(step, choice.data)

    def trust(self, v: Visit, step: dict, data: dict) -> None:
        """Chủ nói đã tự làm lệnh ghi này ở nguồn: sau này hồ sơ bị hủy thì lùi cả nó, theo số liệu chủ đã nhập."""
        if step["type"] != "tool" or "undo" not in step:
            return
        try:
            lines = list(enumerate(resolve(step["for_each"], self.scope))) if "for_each" in step else [(None, None)]
        except (MissingValue, TypeError):
            return
        for line, item in lines:
            key = v.step, v.n, line
            old = self.written.get(key)
            if old and old.sure:
                continue
            try:
                given = self.given(step, item=item)
            except MissingValue:
                given = {}
            self.written[key] = Written(v, step, {**given, **data}, line)

    def route(self, step: dict, data: dict) -> str:
        to = step["next"]
        if isinstance(to, str):
            return to
        if to["field"] not in data:
            raise MissingValue(to["field"])
        value = data[to["field"]]
        return to["cases"].get(str(value).lower() if isinstance(value, bool) else str(value), to["default"])

    def given(self, step: dict, key: str = "with", **more: Any) -> dict:
        return resolve(step.get(key, {}), {**self.scope, **more})

    def until(self, step: dict, key: str) -> datetime:
        return add_wait(self.fx.now(), resolve(step[key], self.scope), self.working_time, self.holidays)

    def settle(self, step: dict, name: str, got: Outcome, good: str) -> str:
        """Bước phải chờ: chỉ kết quả tốt mới để lại dữ liệu cho bước sau."""
        if got.name == "cancelled":
            raise Cancelled
        if got.name not in step["on"]:
            raise StepFailed(f"luồng không có nhánh cho kết quả “{got.name}”")
        self.scope.pop(name, None)
        if got.name == good:
            self.scope[name] = {**dict.fromkeys(step.get("output", {})), **got.data}
        elif got.name == "expired":
            self.why[name] = "quá hạn mà chưa có kết quả"
        return step["on"][got.name]

    # ---- từng loại khối

    async def do_tool(self, v: Visit, step: dict) -> str:
        if "for_each" not in step:
            got = await self.call(v, step, self.given(step), None)
            if got is None:
                return step["on_blocked"]
            self.scope[v.step] = got
            return self.route(step, got)
        lines = resolve(step["for_each"], self.scope)
        if not isinstance(lines, list) or not lines:
            raise StepFailed(f"danh sách {step['for_each']} không có dòng nào")
        if len(lines) > MAX_LINES:
            raise StepFailed(f"danh sách {step['for_each']} có {len(lines)} dòng, nhiều hơn mức {MAX_LINES}; hãy tách hồ sơ")
        results = []
        for i, line in enumerate(lines):
            if self.fx.cancelled():
                raise Cancelled
            got = await self.call(v, step, self.given(step, item=line), i)
            if got is None:
                return step["on_blocked"]
            results.append(got)
        flags = sorted({k for r in results for k, x in r.items() if isinstance(x, bool)})
        data = {"items": results, **{f"all_{k}": all(r.get(k) for r in results) for k in flags}}
        self.scope[v.step] = data
        flag = step["next"]["field"].removeprefix("all_") if isinstance(step["next"], dict) else None
        if short := [f"dòng {i} ({self.brief(line)})" for i, (line, got) in enumerate(zip(lines, results), 1) if got.get(flag) is False]:
            self.why[v.step] = f"chưa xong {', '.join(short)}"
        return self.route(step, data)

    @staticmethod
    def brief(line: Any) -> str:
        values = line.values() if isinstance(line, dict) else [line]
        return ", ".join(_say(x) for x in values if isinstance(x, (str, int, float)))

    async def call(self, v: Visit, step: dict, given: dict, line: int | None) -> dict | None:
        """Gọi tool qua cổng. None là bị chặn và luồng có đường đi cho việc đó."""
        key = v.step, v.n, line
        try:
            got = await self.fx.tool(v, step, given, line)
        except StepFailed:
            if "undo" in step and key not in self.written:
                self.written[key] = Written(v, step, given, line, sure=False)
            raise
        if got.name == "cancelled":
            raise Cancelled
        if (old := self.written.get(key)) and not old.sure:
            del self.written[key]  # giờ đã rõ
        if got.name == "blocked":
            if "on_blocked" in step:
                return None
            raise StepFailed(got.reason or "bị quy tắc chặn")
        if "undo" in step and got.wrote:
            self.written[key] = Written(v, step, {**given, **got.data}, line)
        return got.data

    async def do_rule(self, v: Visit, step: dict) -> str:
        self.scope[v.step] = data = await self.fx.rule(v, step, self.given(step))
        return self.route(step, data)

    async def do_agent(self, v: Visit, step: dict) -> str:
        self.scope[v.step] = data = {**dict.fromkeys(step.get("output", {})), **await self.fx.agent(v, step, self.given(step))}
        return self.route(step, data)

    async def do_human_task(self, v: Visit, step: dict) -> str:
        got = await self.fx.human_task(v, step, self.until(step, "expires_after"), self.notes.get(v.step))
        return self.settle(step, v.step, got, "done")

    async def do_approval(self, v: Visit, step: dict) -> str:
        levels = resolve(step["levels"], self.scope)
        if not levels:
            raise StepFailed("quy tắc không nói ai duyệt")  # không bao giờ coi là tự duyệt
        got = await self.fx.approval(v, step, levels, self.until(step, "expires_after"))
        if got.name == "returned":
            back = step.get("return_to")
            if back is None:
                raise StepFailed("bước này không cho trả lại để sửa")
            if self.rounds[v.step] >= back["max_rounds"]:
                raise StepFailed(f"đã trả lại {back['max_rounds']} lần, không trả lại được nữa")
            self.rounds[v.step] += 1
            self.notes[back["step"]] = got.reason
            return back["step"]
        to = self.settle(step, v.step, got, "approved")
        self.scope[v.step] = {"outcome": got.name, "approver": got.by, "reason": got.reason}
        return to

    async def do_wait_event(self, v: Visit, step: dict) -> str:
        got = await self.fx.wait_event(v, step, self.given(step, "match"), self.until(step, "expires_after"))
        return self.settle(step, v.step, got, "received")

    async def do_timer(self, v: Visit, step: dict) -> str:
        if (await self.fx.timer(v, self.until(step, "wait"))).name == "cancelled":
            raise Cancelled
        return self.route(step, {})

    async def do_notify(self, v: Visit, step: dict) -> str:
        given = self.given(step)
        text = re.sub(r"\{([^{}]*)\}", lambda m: _say(given[m[1]]), step["text"])
        await self.fx.notify(v, step, resolve(step["to"], self.scope), text)
        return self.route(step, {})

    async def do_subflow(self, v: Visit, step: dict) -> str:
        child = await self.fx.subflow(v, step, self.given(step))
        if child.result == "cancelled":
            raise Cancelled
        for i, w in enumerate(child.written):
            self.written[v.step, v.n, f"child {i}"] = replace(w, v=replace(w.v, step=f"{v.step}.{v.n}/{w.v.step}"))
        self.scope[v.step] = data = {"end": child.end}
        return self.route(step, data)

    async def do_parallel(self, v: Visit, step: dict) -> str:
        """Mọi nhánh chạy hết rồi mới đi tiếp. Có nhánh kết thúc luồng thì theo nhánh đó."""
        got = await asyncio.gather(*(self.walk(b, step["join"]) for b in step["branches"]), return_exceptions=True)
        for x in got:
            if isinstance(x, BaseException):
                raise x
        return next((x for x in got if x != step["join"]), step["join"])

    # ---- hoàn tác

    async def undo_all(self) -> None:
        """Lùi các lệnh đã ghi, theo thứ tự ngược. Hồ sơ đang đóng nên chỉ còn thử lại, hoặc để người tự lùi ở nguồn."""
        for w in reversed(self.written.values()):
            while True:
                try:
                    await self.fx.undo(w.v, w.step, w.given, w.line, w.sure)
                    break
                except StepFailed as e:
                    if (await self.fx.stuck(w.v, f"Hoàn tác {w.step.get('name', w.v.step)}: {e}", [])).name != "retry":
                        break
