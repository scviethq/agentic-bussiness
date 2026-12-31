"""Model giả, để tập và để test: không gọi ra ngoài, không hiểu tiếng Việt, chỉ khớp chữ.

Chọn tool có nhãn giống câu hỏi nhất, gọi một lần, rồi đọc lại các dòng đầu của kết quả. Trong câu có mã thay thế thì đưa mã
đó vào tham số. Đủ để BA thấy trọn đường đi của một câu hỏi, không đủ để đánh giá chất lượng trả lời.
"""

from __future__ import annotations

import json
import re
import unicodedata
import uuid
from datetime import date

from . import fake_design

CODE = re.compile(r"\b(?:emp|cus|con|per)_\w+")
SKIP = {"cua", "va", "cho", "toi", "la", "co", "cac", "mot", "theo", "trong", "ngay", "nay", "voi", "duoc", "khong", "nao", "bao", "nhieu", "kem", "xem", "ai", "gi", "the", "so", "giup", "hay"}


def _words(text: str) -> set[str]:
    text = "".join(c for c in unicodedata.normalize("NFD", text.casefold().replace("đ", "d")) if not unicodedata.combining(c))
    return set(re.findall(r"[a-z0-9]+", text)) - SKIP


def _text(message: dict) -> str:
    content = message["content"]
    return content if isinstance(content, str) else " ".join(b.get("text", "") for b in content if b["type"] == "text")


def _fill(tool: dict, question: str) -> dict | None:
    """Tham số đoán được từ câu hỏi. Thiếu cái bắt buộc thì None."""
    schema, out = tool["input_schema"], {}
    codes = CODE.findall(question)
    goods = re.findall(r"\b[A-Z]{2,}-?\d+\b", CODE.sub(" ", question))
    undated = re.sub(r"\d{4}-\d\d-\d\d", " ", CODE.sub(" ", question))  # nền tảng kèm ngày hôm nay vào câu hỏi
    numbers = re.findall(r"(?<![\w-])\d+(?:[.,]\d+)?(?![\d.,]* ?%)", undated)
    for name, spec in schema["properties"].items():
        if name in ("customer_id", "q") and codes:
            out[name] = codes[0]
        elif name == "q" and goods:
            out[name] = goods[0]
        elif name == "items" and goods:
            out[name] = [{"product_id": goods[0], "quantity": float(numbers[0].replace(",", ".")) if numbers else 1}]
        elif name == "discount" and (m := re.search(r"(\d+(?:[.,]\d+)?) ?%", question)):
            out[name] = float(m[1].replace(",", "."))
        elif name == "message":
            out[name] = question
        elif name == "period" and spec.get("type") == "array":  # chưa hiểu "tháng trước", nên lúc nào cũng là tháng này
            out[name] = [date.today().replace(day=1).isoformat(), date.today().isoformat()]
        elif spec.get("enum"):
            out[name] = spec["enum"][0]
    return out if all(k in out for k in schema.get("required", [])) else None


def ask(system: str, tools: list[dict], messages: list[dict]) -> dict:
    if any(t["name"] == "gui_de_xuat" for t in tools):
        return fake_design.ask(tools, messages, _words, _text, _say, _use)
    last = messages[-1]
    results = [b for b in last["content"] if b["type"] == "tool_result"] if isinstance(last["content"], list) else []
    question = next((_text(m) for m in reversed(messages) if m["role"] == "user" and _text(m)), "")
    if results:
        return _say(_read(results[0]))
    finish = next((t for t in tools if t["name"] == "nop_ket_qua"), None)
    if finish:
        return _use(finish, _fill({"input_schema": {**finish["input_schema"], "required": []}}, question) or {})
    asked = _words(question)
    ranked = []
    for tool in tools:
        args, score = _fill(tool, question), len(asked & _words(tool["description"]))
        if args is not None and score:
            doing = bool(asked & {"len", "lap", "tao"}) and tool["name"].startswith("start__")
            ranked.append((score + sum(k != "period" for k in args) + 3 * doing, tool, args))
    if ranked:
        _, tool, args = max(ranked, key=lambda x: x[0])
        return _use(tool, args)
    return _say("Tôi là AI giả nên chỉ trả lời được câu gần giống tên một báo cáo, ví dụ: tồn kho, công nợ quá hạn, đơn bán.")


def _read(result: dict) -> str:
    text = result["content"] if isinstance(result["content"], str) else _text(result)
    try:
        data = json.loads(text)
    except ValueError:
        return text
    rows = data.get("rows", data) if isinstance(data, dict) else data
    rows = rows if isinstance(rows, list) else [rows]
    if not rows:
        return "Không có dòng nào."
    lines = ["- " + ", ".join(f"{k}: {v}" for k, v in r.items() if v is not None) for r in rows[:5]]
    return f"Có {len(rows)} dòng." + "\n" + "\n".join(lines)


def _say(text: str) -> dict:
    return _reply("end_turn", [{"type": "text", "text": text}])


def _use(tool: dict, args: dict) -> dict:
    return _reply("tool_use", [{"type": "tool_use", "id": f"fake_{uuid.uuid4().hex}", "name": tool["name"], "input": args}])


def _reply(stop: str, content: list[dict]) -> dict:
    return {"model": "gia", "stop": stop, "content": content, "tokens": {"in": 0, "out": 0, "cache_write": 0, "cache_read": 0}, "cost_vnd": 0.0}
