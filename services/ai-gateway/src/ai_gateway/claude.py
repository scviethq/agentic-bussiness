"""Model thật, qua API của Anthropic."""

from __future__ import annotations

import os

import anthropic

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


class Failed(Exception):
    """Lời báo viết cho người dùng đọc, không kèm nội dung đã gửi. `status`: mã HTTP trả cho bên gọi."""

    def __init__(self, said: str, status: int = 502):
        super().__init__(said)
        self.status = status


def _client(key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=key, timeout=180.0, max_retries=2)


def profile(name: str) -> tuple[str, str]:
    model, _, effort = (os.environ.get(f"AI_MODEL_{name.upper()}") or PROFILES[name]).partition(":")
    return model, effort or "medium"


def _guard(work):
    try:
        return work()
    except anthropic.AuthenticationError as e:
        raise Failed("Nhà cung cấp AI không nhận khóa này", 409) from e
    except anthropic.PermissionDeniedError as e:
        raise Failed("Khóa AI này chưa được phép dùng model đang chọn", 409) from e
    except anthropic.NotFoundError as e:
        raise Failed("Nhà cung cấp AI không có model đang chọn", 409) from e
    except anthropic.RateLimitError as e:
        raise Failed("Nhà cung cấp AI đang giới hạn số lượt, hãy thử lại sau ít phút", 503) from e
    except anthropic.APIStatusError as e:
        raise Failed("Nhà cung cấp AI đang có sự cố, hãy thử lại sau" if e.status_code >= 500 else f"Nhà cung cấp AI không nhận câu hỏi này (mã {e.status_code})") from e
    except anthropic.APIConnectionError as e:
        raise Failed("Không nối được tới nhà cung cấp AI", 503) from e


def try_key(key: str) -> None:
    client = _client(key)
    for name in PROFILES:
        _guard(lambda: client.models.retrieve(profile(name)[0]))


def ask(key: str, name: str, system: str, tools: list[dict], messages: list[dict]) -> dict:
    model, effort = profile(name)
    got = _guard(lambda: _client(key).beta.messages.create(
        model=model, max_tokens=MAX_TOKENS, system=system, tools=tools, messages=messages, output_config={"effort": effort},
        cache_control={"type": "ephemeral"}, betas=["server-side-fallback-2026-07-01"], fallbacks="default"))
    u = got.usage
    tokens = {"in": u.input_tokens, "out": u.output_tokens, "cache_write": u.cache_creation_input_tokens or 0, "cache_read": u.cache_read_input_tokens or 0}
    price = PRICES.get(got.model) or max(PRICES.values())
    usd = sum(n * p for n, p in zip(tokens.values(), price)) / 1_000_000
    return {"model": got.model, "stop": got.stop_reason, "content": [b.to_dict(mode="json") for b in got.content], "tokens": tokens,
            "cost_vnd": round(usd * float(os.environ.get("USD_VND", "27000")), 2)}
