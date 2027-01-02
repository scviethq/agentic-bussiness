"""Model Gemini của Google, qua generateContent."""

from __future__ import annotations

import json
import os

from . import rest

LABEL = "Google Gemini"
PROFILES = {"fast": "gemini-4-carbon:low", "default": "gemini-4-carbon:medium", "strong": "gemini-4-carbon:high"}
#: Vào, ra, ghi đệm, đọc đệm.
PRICES = {"gemini-4-carbon": (4.0, 20.0, 5.0, 0.2), "gemini-4-neon": (3.0, 15.0, 3.75, 0.15), "gemini-4-hydrogen": (1.5, 7.5, 1.875, 0.075),
          "gemini-helium": (1.5, 7.5, 1.875, 0.075), "gemini-3.8-flash": (1.5, 7.5, 1.5, 0.15), "gemini-3.5-flash-lite": (0.3, 2.5, 0.3, 0.03)}
MAX_TOKENS = 32_000  # gồm cả phần suy nghĩ
REFUSED = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}


def profile(name: str) -> tuple[str, str]:
    return rest.profile("AI_GEMINI", name, PROFILES)


def _call(key: str, method: str, path: str, body: dict | None = None) -> dict:
    # Khóa đi trong tiêu đề, không nằm trong địa chỉ, để không lọt vào nhật ký nào.
    return rest.call(method, os.environ.get("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com") + "/v1beta" + path, {"x-goog-api-key": key}, body)


def try_key(key: str) -> None:
    _call(key, "GET", "/models")


def _contents(messages: list[dict]) -> list[dict]:
    """Lời gọi công cụ do bên khác viết thì kể lại bằng chữ: Gemini không nhận lời gọi thiếu chữ ký của chính nó."""
    out, called = [], {}
    for m in messages:
        role, content = ("model" if m["role"] == "assistant" else "user"), m["content"]
        if own := rest.mine("gemini", content):
            called |= {b["id"]: b["name"] for b in content if b["type"] == "tool_use"}
            out.append(own)
            continue
        parts: list[dict] = []
        for b in [{"type": "text", "text": content}] if isinstance(content, str) else content:
            if b["type"] == "text":
                parts.append({"text": b["text"]})
            elif b["type"] == "tool_use":
                parts.append({"text": f"[Đã gọi {b['name']} với {json.dumps(b['input'], ensure_ascii=False)}]"})
            elif b["type"] == "tool_result":
                said, id_ = rest.flat(b["content"]), b["tool_use_id"]
                if id_ in called:
                    answer = {"name": called[id_], "response": {"error" if b.get("is_error") else "result": said}}
                    parts.append({"functionResponse": answer if id_.startswith("noid-") else {"id": id_, **answer}})
                else:
                    parts.append({"text": f"[Kết quả công cụ{' báo lỗi' if b.get('is_error') else ''}: {said}]"})
        if parts:
            out.append({"role": role, "parts": parts})
    return out


def ask(key: str, name: str, system: str, tools: list[dict], messages: list[dict]) -> dict:
    model, effort = profile(name)
    got = _call(key, "POST", f"/models/{model}:generateContent", {
        "systemInstruction": {"parts": [{"text": system}]}, "contents": _contents(messages),
        **({"tools": [{"functionDeclarations": [{"name": t["name"], "description": t.get("description", ""), "parametersJsonSchema": t["input_schema"]} for t in tools]}]} if tools else {}),
        "generationConfig": {"maxOutputTokens": MAX_TOKENS, "thinkingConfig": {"thinkingLevel": effort.upper()}}})
    first = (got.get("candidates") or [{}])[0]
    content, why = first.get("content") or {}, first.get("finishReason")
    parts = content.get("parts") or []
    calls = [{"type": "tool_use", "id": c.get("id") or f"noid-{len(messages)}-{i}", "name": c["name"], "input": c.get("args") or {}}
             for i, c in enumerate(p["functionCall"] for p in parts if "functionCall" in p)]
    text = [{"type": "text", "text": p["text"]} for p in parts if p.get("text") and not p.get("thought")]
    if why in REFUSED or (got.get("promptFeedback") or {}).get("blockReason"):
        stop = "refusal"
    elif why == "MAX_TOKENS":
        stop = "max_tokens"
    elif why != "STOP":
        raise rest.Failed(*rest.GARBLED)
    else:
        stop = "tool_use" if calls else "end_turn"
    u = got.get("usageMetadata") or {}
    read = u.get("cachedContentTokenCount") or 0
    tokens = {"in": u.get("promptTokenCount", 0) - read, "out": (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0), "cache_write": 0, "cache_read": read}
    return {"model": got.get("modelVersion") or model, "stop": stop, "content": [*([rest.raw("gemini", content)] if parts else []), *text, *calls],
            "tokens": tokens, "cost_vnd": rest.cost(tokens, PRICES.get(model) or max(PRICES.values()))}
