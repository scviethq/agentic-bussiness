"""Chạy luồng với câu trả lời viết sẵn, bằng đúng bộ thông dịch của bộ máy. Dùng cho kịch bản mẫu (K25) và cho test."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .flow import FlowResult, Outcome, StepFailed, Visit, _Run, needed_fields, run_flow
from .refs import MissingValue
from .rules import NoRule, decide, triggered
from .worktime import LOCAL

NOW = datetime(2026, 12, 26, 16, 30, tzinfo=LOCAL)  # thứ Bảy, gần hết giờ làm


@dataclass(frozen=True)
class Call:
    step: str
    line: int | None
    given: dict


class Scripted:
    """`Effects` trả lời theo kịch bản. Một bước có thể có một câu trả lời dùng mãi, hoặc một danh sách dùng lần lượt."""

    def __init__(self, answers: dict[str, Any], *, rules: dict | None = None, params: dict | None = None, facts: dict | None = None,
                 decisions: Iterable[Outcome] = (), cancel_during: str | None = None, undo_fails: int = 0):
        self.answers = {k: list(a) if isinstance(a, list) else a for k, a in answers.items()}
        self.rules, self.params, self.facts = rules or {}, params or {}, facts or {}
        self.decisions, self.cancel_during, self.undo_fails = list(decisions), cancel_during, undo_fails
        self.stop = False
        self.calls: list[Call] = []
        self.undone: list[tuple] = []
        self.unsure: list[tuple] = []  # lệnh không rõ đã ghi chưa mà luồng nhờ tìm lại lúc lùi
        self.sent: list[tuple[Any, str]] = []
        self.notes: list[str | None] = []
        self.stuck_reasons: list[str] = []
        self.deadlines: dict[str, datetime] = {}

    def answer(self, step: str, default: str | None = None) -> Outcome:
        got = self.answers.get(step)
        if isinstance(got, list):
            got = got.pop(0) if got else None
        if got is None:
            if default is None:
                raise StepFailed("kịch bản chưa có câu trả lời cho bước này")
            return Outcome(default)
        if isinstance(got, Exception):
            raise got
        return got

    def now(self) -> datetime:
        return NOW

    def cancelled(self) -> bool:
        return self.stop

    async def tool(self, v: Visit, step: dict, given: dict, line: int | None) -> Outcome:
        self.calls.append(Call(v.step, line, given))
        self.stop |= v.step == self.cancel_during
        return self.answer(v.step, "ok")

    async def rule(self, v: Visit, step: dict, given: dict) -> dict:
        return decide(self.rules[step["rule_id"]], given, self.facts.get(step["rule_id"], {}), self.params)

    async def human_task(self, v: Visit, step: dict, until: datetime, note: str | None) -> Outcome:
        self.deadlines[v.step] = until
        self.notes.append(note)
        return self.answer(v.step)

    async def approval(self, v: Visit, step: dict, levels: list, until: datetime) -> Outcome:
        self.deadlines[v.step] = until
        return self.answer(v.step)

    async def wait_event(self, v: Visit, step: dict, match: dict, until: datetime) -> Outcome:
        self.deadlines[v.step] = until
        return self.answer(v.step)

    async def timer(self, v: Visit, until: datetime) -> Outcome:
        self.deadlines[v.step] = until
        return self.answer(v.step, "done")

    async def agent(self, v: Visit, step: dict, given: dict) -> dict:
        return self.answer(v.step).data

    async def notify(self, v: Visit, step: dict, to: Any, text: str) -> None:
        self.sent.append((to, text))

    async def subflow(self, v: Visit, step: dict, given: dict) -> FlowResult:
        return FlowResult(self.answer(v.step).data["end"], "success", [])

    async def stuck(self, v: Visit, reason: str, needs: list[str] | None) -> Outcome:
        self.stuck_reasons.append(reason)
        choice = self.decisions.pop(0) if self.decisions else Outcome("cancel")
        self.stop |= choice.name == "cancel"
        return choice

    async def undo(self, v: Visit, step: dict, given: dict, line: int | None, sure: bool) -> None:
        if self.undo_fails:
            self.undo_fails -= 1
            raise StepFailed("phần mềm nguồn đang ngừng")
        if sure:
            self.undone.append((step["undo"], line, given))
        else:
            self.unsure.append((v.step, line))


class _Sample(Scripted):
    """Kịch bản của BA: câu trả lời cho bước `for_each` viết một lần cho cả danh sách, và dừng ở điểm ngoại lệ là hợp lệ."""

    def __init__(self, doc: dict, test: dict, params: dict):
        answers = {}
        for name, a in test["answers"].items():
            data = a.get("data", {})
            if "for_each" in doc["workflows"][test["workflow_id"]]["steps"].get(name, {}):
                data = {k.removeprefix("all_"): x for k, x in data.items() if k != "items"}
            answers[name] = Outcome(a.get("outcome", "ok"), data)
        super().__init__(answers, rules=doc.get("rules", {}), params=params, facts=test.get("facts", {}))


class _Asks(Exception):
    """Diễn tập tới một bước chưa có câu trả lời."""

    def __init__(self, step: str, missing: str | None = None):
        self.step, self.missing = step, missing


class _TooLong(Exception):
    pass


class _Rehearsal(_Sample):
    """Như kịch bản mẫu, nhưng thiếu câu trả lời thì dừng lại hỏi thay vì tính là hỏng."""

    def __init__(self, doc: dict, flow: dict, test: dict, params: dict):
        super().__init__({**doc, "workflows": {**doc.get("workflows", {}), test["workflow_id"]: flow}}, test, params)
        self.flow, self.turns = flow, 0

    def cancelled(self) -> bool:
        self.turns += 1
        if self.turns > 500:  # bản đang vẽ có thể còn vòng
            raise _TooLong
        return super().cancelled()

    def answer(self, step: str, default: str | None = None) -> Outcome:
        if step not in self.answers and (default is None or needed_fields(self.flow, step)):
            raise _Asks(step)
        return super().answer(step, default)

    async def subflow(self, v: Visit, step: dict, given: dict) -> FlowResult:
        if "end" not in self.answer(v.step).data:
            raise _Asks(v.step)
        return await super().subflow(v, step, given)

    async def rule(self, v: Visit, step: dict, given: dict) -> dict:
        try:
            return await super().rule(v, step, given)
        except MissingValue as e:
            name = e.path.removeprefix("$").split(".", 1)[-1]
            if name in self.rules[step["rule_id"]].get("facts", {}):
                raise _Asks(v.step, name) from e
            raise


class _Traced(_Run):
    """Ghi lại đã đi những đường nào, để vẽ lên hình."""

    def __init__(self, *args: Any):
        super().__init__(*args)
        self.path: list[dict] = []

    async def visit(self, name: str) -> str:
        to = await super().visit(name)
        self.path.append({"step": name, "to": to, "data": self.scope.get(name) or {}})
        return to


def rehearse(doc: dict, flow: dict, given: dict, answers: dict, facts: dict, params: dict) -> dict:
    """Đi thử một luồng, có thể là bản đang vẽ chưa lưu. `asks` là bước đang chờ câu trả lời; trống là đã chạy xong."""
    out: dict[str, Any] = {"path": [], "asks": None, "missing": None, "end": None, "result": None, "reason": None, "error": None}
    params = {k: p["default"] for k, p in doc.get("params", {}).items()} | params
    try:
        fx = _Rehearsal(doc, flow, {"workflow_id": "wf_thu", "answers": answers, "facts": facts}, params)
        run = _Traced(flow, given, params, doc["business"].get("working_time"), fx)
    except (TypeError, ValueError, LookupError, AttributeError):
        return out | {"error": "Luồng còn chỗ khai chưa đủ để chạy thử"}
    try:
        r = _run(run.go())
        out |= {"end": r.end or None, "result": r.result, "reason": fx.stuck_reasons[0] if fx.stuck_reasons else None}
    except _Asks as e:
        out |= {"asks": e.step, "missing": e.missing}
    except _TooLong:
        out["error"] = "Luồng chạy vòng mãi không tới điểm kết thúc"
    except KeyError as e:
        out["error"] = f"Luồng dừng vì không có “{e.args[0]}”. Xem lại chỗ nối giữa các bước"
    except (TypeError, ValueError, ArithmeticError, LookupError, AttributeError):
        out["error"] = "Không chạy tiếp được, có số liệu điền sai kiểu, ví dụ chữ nằm ở chỗ cần con số"
    return out | {"path": run.path}


def run_tests(doc: dict) -> list[str]:
    """K25: chạy mọi kịch bản mẫu, trả lời báo cho kịch bản ra khác mong đợi."""
    return [f"Kịch bản “{doc['tests'][k]['name']}”: {'; '.join(wrong)}" for k, wrong in test_results(doc).items() if wrong]


def test_results(doc: dict, flows: bool = True) -> dict[str, list[str]]:
    """Mỗi kịch bản mẫu ra khác mong đợi ở đâu; danh sách rỗng là đạt. Luồng còn sai thì bỏ qua kịch bản của luồng (`flows`)."""
    out = {}
    defaults = {k: p["default"] for k, p in doc.get("params", {}).items()}
    for key, test in doc.get("tests", {}).items():
        if "workflow_id" in test and not flows:
            continue
        params = {**defaults, **test.get("params", {})}
        try:
            out[key] = _rule_wrong(doc, test, params) if "rule_id" in test else _flow_wrong(doc, test, params)
        except (MissingValue, NoRule) as e:
            out[key] = [f"không chạy được, {e}"]
        except (TypeError, ValueError, ArithmeticError, LookupError, AttributeError):
            # Schema không biết kiểu của từng ô trong kịch bản. Hay gặp nhất: con số nằm trong dấu ngoặc kép.
            out[key] = ["không chạy được, có số liệu viết sai kiểu, ví dụ con số nằm trong dấu ngoặc kép"]
    return out


def _run(work: Coroutine) -> Any:
    """Chạy trong vòng lặp riêng, vì người gọi có thể đang ở trong một vòng lặp asyncio khác."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(work)
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(asyncio.run, work).result()


_ACTIONS = {"auto": "tự duyệt", "approve": "cần duyệt"}


def _rule_wrong(doc: dict, test: dict, params: dict) -> list[str]:
    rule, facts, want = doc["rules"][test["rule_id"]], test.get("facts", {}), test["expect"]
    if rule["kind"] == "hard":
        got = {"triggered": triggered(rule, test["input"], facts, params)}
    else:
        got = decide(rule, test["input"], facts, params)
        got["levels"] = [[a["role_id"] for a in level] for level in got["levels"]]
        if "action" in want and got["action"] != want["action"]:
            want = {"action": want["action"]}  # hành động đã khác thì cấp duyệt khác là đương nhiên

    def say(key: str, value: Any) -> str:
        if key == "triggered":
            return "quy tắc chặn" if value else "không chặn"
        if key == "action":
            return _ACTIONS.get(value, f"“{value}”")
        if key == "levels":
            named = [" hoặc ".join(doc["roles"].get(r, {}).get("label", r) for r in level) for level in value]
            return f"{', rồi '.join(named)} duyệt" if named else "không ai phải duyệt"
        return str(value)

    return [f"mong đợi {say(k, want[k])}, thực tế {say(k, got.get(k))}" for k in want if got.get(k) != want[k]]


def _flow_wrong(doc: dict, test: dict, params: dict) -> list[str]:
    flow, want = doc["workflows"][test["workflow_id"]], test["expect"]
    fx = _Sample(doc, test, params)
    r = _run(run_flow(flow, test["input"], params, doc["business"].get("working_time"), fx))
    went = {v.step for v in r.visits}

    def step(key: str) -> str:
        return f"bước “{flow['steps'].get(key, {}).get('name', key)}”"

    out = []
    if r.end != want["end"]:
        why = f", vì {fx.stuck_reasons[0]}" if fx.stuck_reasons else ""
        out.append(f"mong đợi kết thúc ở “{want['end']}”, thực tế ở “{r.end}”{why}")
    out += [f"không đi qua {step(s)}" for s in want.get("visits", []) if s not in went]
    out += [f"vẫn đi qua {step(s)}" for s in want.get("skips", []) if s in went]
    return out
