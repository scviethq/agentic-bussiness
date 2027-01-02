"""Model của OpenAI, qua Responses API."""

from __future__ import annotations

import json
import os

from . import rest

LABEL = "OpenAI"
PROFILES = {"fast": "gpt-6.2-sol:low", "default": "gpt-6.2-sol:medium", "strong": "gpt-6.2-sol:high"}
#: Vào, ra, ghi đệm, đọc đệm. Bảng giá không ghi giá ghi đệm nên tính dư 1,25 lần giá vào.
PRICES = {"gpt-6.3-astra": (8.0, 40.0, 10.0, 0.4), "gpt-6.2-sol": (2.0, 10.0, 2.5, 0.1), "gpt-6.1-terra": (1.0, 5.0, 1.25, 0.05), "gpt-6-luna": (0.1, 0.5, 0.125, 0.01)}
#: Câu hỏi dài hơn ngần này token thì giá vào gấp đôi, giá ra gấp rưỡi.
LONG = 272_000
MAX_TOKENS = 32_000  # gồm cả phần suy nghĩ


def profile(name: str) -> tuple[str, str]:
    return rest.profile("AI_OPENAI", name, PROFILES)


def _call(key: str, method: str, path: str, body: dict | None = None) -> dict:
    return rest.call(method, os.environ.get("OPENAI_BASE_URL", "https://api.openai.com") + path, {"Authorization": f"Bearer {key}"}, body)


def try_key(key: str) -> None:
    for model in {profile(name)[0] for name in PROFILES}:
        _call(key, "GET", f"/v1/models/{model}")


def _items(m: dict) -> list[dict]:
    content = m["content"]
    if (own := rest.mine("openai", content)) is not None:
        return own
    if isinstance(content, str):
        return [{"role": m["role"], "content": content}]
    out = []
    for b in content:
        if b["type"] == "text":
            out.append({"role": m["role"], "content": b["text"]})
        elif b["type"] == "tool_use":
            out.append({"type": "function_call", "call_id": b["id"], "name": b["name"], "arguments": json.dumps(b["input"], ensure_ascii=False)})
        elif b["type"] == "tool_result":
            said = rest.flat(b["content"])
            out.append({"type": "function_call_output", "call_id": b["tool_use_id"], "output": f"Lỗi: {said}" if b.get("is_error") else said})
    return out


def _input(arguments: str) -> dict:
    """Tham số hỏng thì coi như trống: công cụ sẽ báo thiếu gì để model gọi lại."""
    try:
        value = json.loads(arguments)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def ask(key: str, name: str, system: str, tools: list[dict], messages: list[dict]) -> dict:
    model, effort = profile(name)
    got = _call(key, "POST", "/v1/responses", {
        "model": model, "instructions": system, "input": [i for m in messages for i in _items(m)], "max_output_tokens": MAX_TOKENS,
        "tools": [{"type": "function", "name": t["name"], "description": t.get("description", ""), "parameters": t["input_schema"], "strict": False} for t in tools],
        "reasoning": {"effort": effort}, "store": False, "include": ["reasoning.encrypted_content"]})
    output, status = got.get("output") or [], got.get("status")
    parts = [p for i in output if i["type"] == "message" for p in i["content"]]
    calls = [{"type": "tool_use", "id": i["call_id"], "name": i["name"], "input": _input(i["arguments"])} for i in output if i["type"] == "function_call"]
    if any(p["type"] == "refusal" for p in parts) or (status == "incomplete" and (got.get("incomplete_details") or {}).get("reason") == "content_filter"):
        stop = "refusal"
    elif status == "incomplete":
        stop = "max_tokens"
    elif status != "completed":
        raise rest.Failed(*rest.TROUBLE)
    else:
        stop = "tool_use" if calls else "end_turn"
    u = got.get("usage") or {}
    seen, known = u.get("input_tokens", 0), u.get("input_tokens_details") or {}
    read, write = known.get("cached_tokens") or 0, known.get("cache_write_tokens") or 0
    tokens = {"in": seen - read - write, "out": u.get("output_tokens", 0), "cache_write": write, "cache_read": read}
    price = PRICES.get(model) or max(PRICES.values())
    if seen > LONG:
        price = (price[0] * 2, price[1] * 1.5, price[2] * 2, price[3] * 2)
    text = [{"type": "text", "text": p["text"]} for p in parts if p["type"] == "output_text" and p["text"]]
    return {"model": got.get("model") or model, "stop": stop, "content": [rest.raw("openai", output), *text, *calls], "tokens": tokens, "cost_vnd": rest.cost(tokens, price)}
