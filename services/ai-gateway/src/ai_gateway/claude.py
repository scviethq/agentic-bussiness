"""Model thật, qua API của Anthropic."""

from __future__ import annotations

import anthropic

from . import rest

LABEL = "Anthropic"
#: Cỡ model khai ở bản thiết kế → (model, mức suy nghĩ). Quản trị kỹ thuật đổi bằng biến môi trường, không phải phát hành lại.
PROFILES = {"fast": "claude-opus-5-6:low", "default": "claude-opus-5-6:medium", "strong": "claude-opus-5-6:high"}
#: USD cho một triệu token: vào, ra, ghi bộ nhớ đệm, đọc bộ nhớ đệm. Model lạ thì tính theo giá cao nhất ở đây.
PRICES = {
    "claude-opus-5-6": (4.0, 20.0, 5.0, 0.2),
    "claude-opus-5-5": (4.0, 20.0, 5.0, 0.2),
    "claude-opus-5": (5.0, 25.0, 6.25, 0.5),
    "claude-opus-4-8": (5.0, 25.0, 6.25, 0.5),
    "claude-sonnet-5-6": (2.0, 10.0, 2.5, 0.1),
}
MAX_TOKENS = 16_000


def _client(key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=key, timeout=180.0, max_retries=2)


def profile(name: str) -> tuple[str, str]:
    return rest.profile("AI_MODEL", name, PROFILES)


def _guard(work):
    try:
        return work()
    except anthropic.AuthenticationError as e:
        raise rest.Failed(*rest.BAD_KEY) from e
    except anthropic.PermissionDeniedError as e:
        raise rest.Failed(*rest.NOT_ALLOWED) from e
    except anthropic.NotFoundError as e:
        raise rest.Failed(*rest.NO_MODEL) from e
    except anthropic.RateLimitError as e:
        raise rest.Failed(*rest.TOO_FAST) from e
    except anthropic.APIStatusError as e:
        raise rest.Failed(*(rest.TROUBLE if e.status_code >= 500 else rest.odd(e.status_code))) from e
    except anthropic.APIConnectionError as e:
        raise rest.Failed(*rest.UNREACHABLE) from e


def _own(m: dict) -> dict:
    """Bỏ nguyên văn của bên khác, vì ở đây không đọc được."""
    return m if isinstance(m["content"], str) else {**m, "content": [b for b in m["content"] if b["type"] != "raw"]}


def try_key(key: str) -> None:
    client = _client(key)
    for name in PROFILES:
        _guard(lambda: client.models.retrieve(profile(name)[0]))


def ask(key: str, name: str, system: str, tools: list[dict], messages: list[dict]) -> dict:
    model, effort = profile(name)
    got = _guard(lambda: _client(key).beta.messages.create(
        model=model, max_tokens=MAX_TOKENS, system=system, tools=tools, messages=[_own(m) for m in messages], output_config={"effort": effort},
        cache_control={"type": "ephemeral"}, betas=["server-side-fallback-2026-07-01"], fallbacks="default"))
    u = got.usage
    tokens = {"in": u.input_tokens, "out": u.output_tokens, "cache_write": u.cache_creation_input_tokens or 0, "cache_read": u.cache_read_input_tokens or 0}
    return {"model": got.model, "stop": got.stop_reason, "content": [b.to_dict(mode="json") for b in got.content], "tokens": tokens,
            "cost_vnd": rest.cost(tokens, PRICES.get(got.model) or max(PRICES.values()))}
