"""Vòng lặp của một lượt AI: hỏi model, chạy tool nó chọn, đưa kết quả lại, cho tới khi có câu trả lời.

Tin nhắn chỉ thêm vào cuối và giữ nguyên từng khối model trả về: model từ chối một hội thoại đã bị sửa phần trước.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import forms

SAID = {
    "refusal": "AI từ chối trả lời câu này",
    "max_tokens": "Câu trả lời quá dài nên bị cắt. Hãy hỏi hẹp hơn",
    "model_context_window_exceeded": "Hội thoại đã quá dài. Hãy mở hội thoại mới",
    "limit": "AI đã dùng hết số bước hoặc chi phí cho một lượt mà chưa xong. Hãy hỏi hẹp hơn",
}


@dataclass(frozen=True)
class Limits:
    steps: int
    cost_vnd: float


@dataclass(frozen=True)
class Answer:
    """Kết quả một tool, đúng thứ AI được đọc. `done`: đã nộp xong kết quả cuối."""

    text: str
    error: bool = False
    done: bool = False


@dataclass(frozen=True)
class End:
    how: str  # done, submitted, hoặc một khóa của SAID
    text: str
    messages: list[dict]
    steps: int
    cost_vnd: float
    fake: bool

    @property
    def problem(self) -> str | None:
        return None if self.how in ("done", "submitted") else SAID.get(self.how, "AI dừng giữa chừng. Hãy hỏi lại")


class State(TypedDict, total=False):
    messages: list[dict]
    steps: int
    cost: float
    fake: bool
    how: str | None


def run(ask: Callable[[list[dict]], dict], tool: Callable[[str, dict], Answer], messages: list[dict], limits: Limits,
        keep: Callable[[dict], None] = lambda _: None, steps: int = 0, cost_vnd: float = 0) -> End:
    """`ask` hỏi model với cả hội thoại. `keep` lưu từng tin mới trước khi đi tiếp."""

    def model(s: State) -> State:
        if s["steps"] >= limits.steps or s["cost"] >= limits.cost_vnd:
            return {"how": "limit"}
        got = ask(s["messages"])
        now: State = {"steps": s["steps"] + 1, "cost": s["cost"] + got["cost_vnd"], "fake": not got["abroad"]}
        if got["stop"] not in ("end_turn", "tool_use"):
            return {**now, "how": got["stop"] or "unknown"}  # phần dở dang không đưa vào hội thoại
        said = {"role": "assistant", "content": got["content"]}
        if got["content"]:
            keep(said)
        return {**now, "messages": [*s["messages"], said] if got["content"] else s["messages"], "how": None if got["stop"] == "tool_use" else "done"}

    def tools(s: State) -> State:
        results, done = [], False
        for b in s["messages"][-1]["content"]:
            if b["type"] == "tool_use":
                a = tool(b["name"], b["input"])
                done |= a.done
                results.append({"type": "tool_result", "tool_use_id": b["id"], "content": a.text, **({"is_error": True} if a.error else {})})
        said = {"role": "user", "content": results}
        keep(said)
        return {"messages": [*s["messages"], said], "how": "submitted" if done else None}

    g = StateGraph(State)
    g.add_node("model", model)
    g.add_node("tools", tools)
    g.add_edge(START, "model")
    g.add_conditional_edges("model", lambda s: END if s["how"] else "tools")
    g.add_conditional_edges("tools", lambda s: END if s["how"] else "model")
    s = g.compile().invoke({"messages": messages, "steps": steps, "cost": cost_vnd, "fake": False, "how": None}, {"recursion_limit": 2 * limits.steps + 5})
    last = s["messages"][-1]
    text = "\n\n".join(b["text"] for b in last["content"] if b["type"] == "text") if s["how"] == "done" and last["role"] == "assistant" else ""
    return End(s["how"], text, s["messages"], s["steps"], s["cost"], s["fake"])


def unanswered(messages: list[dict]) -> list[dict]:
    """Lượt trước bị ngắt lúc tool đang chạy: model đòi mọi lần gọi đều phải có kết quả."""
    if not messages or messages[-1]["role"] != "assistant":
        return []
    return [{"type": "tool_result", "tool_use_id": b["id"], "content": "Bị ngắt giữa chừng, chưa có kết quả", "is_error": True}
            for b in messages[-1]["content"] if b["type"] == "tool_use"]


# ---- khuôn tham số

DATE = {"type": "string", "description": "Ngày dạng năm-tháng-ngày, ví dụ 2026-12-30"}
TYPES = {"string": {"type": "string"}, "number": {"type": "number"}, "money": {"type": "integer", "description": "Số tiền, đồng"},
         "percent": {"type": "number", "description": "Từ 0 đến 100"}, "boolean": {"type": "boolean"}, "date": DATE, "object": {"type": "object"}}
LISTS = {
    "period": {"type": "array", "items": DATE, "description": "Kỳ, gồm ngày đầu và ngày cuối"},
    "items": {"type": "array", "description": "Các dòng hàng", "items": {
        "type": "object", "properties": {"product_id": {"type": "string", "description": "Mã hàng"}, "quantity": {"type": "number"}}, "required": ["product_id", "quantity"]}},
}
HINTS = {"customer_id": "Mã khách, hoặc mã thay thế dạng cus_…", "q": "Chữ cần tìm: mã, tên, hoặc mã thay thế"}


def schema(fields: dict, optional: bool = False) -> dict:
    """Khuôn JSON từ các ô đã khai trong danh mục hay bản thiết kế. `optional`: không ô nào bắt buộc."""
    out = {}
    for name, f in fields.items():
        kind = LISTS.get(name, {"type": "array"}) if f["type"] == "list" else TYPES[f["type"]]
        hint = ". ".join(x for x in (f.get("label"), HINTS.get(name), kind.get("description")) if x)
        out[name] = {**kind, **({"description": hint} if hint else {})}
    return {"type": "object", "properties": out, "required": [] if optional else [k for k, f in fields.items() if f.get("required")], "additionalProperties": False}


def problem(fields: dict, data: dict) -> str | None:
    """Tham số AI đưa có đúng khuôn không. Model có thể đưa sai kiểu dù đã được cho khuôn."""
    if why := forms.problem(fields, data):
        return why
    for name, v in data.items():
        if fields[name]["type"] != "list" or v is None:
            continue
        if name == "period" and not (len(v) == 2 and all(map(forms._is_date, v)) and date.fromisoformat(v[0]) <= date.fromisoformat(v[1])):
            return "period phải là [ngày đầu, ngày cuối]"
        if name == "items" and not all(isinstance(x, dict) and set(x) == {"product_id", "quantity"} and isinstance(x["product_id"], str) and forms._number(x["quantity"]) and x["quantity"] > 0 for x in v):
            return "Mỗi dòng của items phải có đúng product_id và quantity lớn hơn 0"
    return None


def text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)
