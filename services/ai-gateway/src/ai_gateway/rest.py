"""Gọi nhà cung cấp AI không có thư viện riêng ở đây, và đổi lỗi của họ thành lời cho người dùng đọc."""

from __future__ import annotations

import os
import time

import httpx


class Failed(Exception):
    """Lời báo viết cho người dùng đọc, không kèm nội dung đã gửi. `status`: mã HTTP trả cho bên gọi."""

    def __init__(self, said: str, status: int = 502):
        super().__init__(said)
        self.status = status


#: Lời báo và mã, dùng bằng Failed(*BAD_KEY).
BAD_KEY = ("Nhà cung cấp AI không nhận khóa này", 409)
NOT_ALLOWED = ("Khóa AI này chưa được phép dùng model đang chọn", 409)
NO_MODEL = ("Nhà cung cấp AI không có model đang chọn", 409)
NO_MONEY = ("Tài khoản ở nhà cung cấp AI đã hết tiền hoặc chạm trần chi tiêu", 409)
TOO_FAST = ("Nhà cung cấp AI đang giới hạn số lượt, hãy thử lại sau ít phút", 503)
TROUBLE = ("Nhà cung cấp AI đang có sự cố, hãy thử lại sau",)
UNREACHABLE = ("Không nối được tới nhà cung cấp AI", 503)
GARBLED = ("AI trả lời không đúng dạng, hãy hỏi lại",)

#: Nghỉ bao nhiêu giây trước mỗi lần thử lại.
WAITS = (1.0, 4.0)


def odd(code: int) -> tuple:
    return (f"Nhà cung cấp AI không nhận câu hỏi này (mã {code})",)


def _why(r: httpx.Response) -> tuple:
    text = r.text
    if r.status_code == 401 or "API_KEY_INVALID" in text:
        return BAD_KEY
    if r.status_code == 402 or any(w in text for w in ("credit_balance_exhausted", "insufficient_quota", "spend_limit_exceeded")):
        return NO_MONEY
    known = {403: NOT_ALLOWED, 404: NO_MODEL, 429: TOO_FAST}
    return known.get(r.status_code) or (TROUBLE if r.status_code >= 500 else odd(r.status_code))


def call(method: str, url: str, headers: dict[str, str], body: dict | None = None) -> dict:
    for wait in (*WAITS, None):
        try:
            r = httpx.request(method, url, headers=headers, json=body, timeout=180.0)
            bad = None if r.is_success else _why(r)
        except httpx.TransportError:
            bad = UNREACHABLE
        if bad is None:
            try:
                return r.json()
            except ValueError as e:
                raise Failed(*TROUBLE) from e
        if wait is None or bad not in (TOO_FAST, TROUBLE, UNREACHABLE):
            raise Failed(*bad)
        time.sleep(wait)
    raise AssertionError


def profile(prefix: str, name: str, known: dict[str, str]) -> tuple[str, str]:
    """(model, mức suy nghĩ). Quản trị kỹ thuật đổi bằng biến môi trường, không phải phát hành lại."""
    model, _, effort = (os.environ.get(f"{prefix}_{name.upper()}") or known[name]).partition(":")
    return model, effort or "medium"


def cost(tokens: dict[str, int], price: tuple[float, ...]) -> float:
    """Đồng. `price`: USD cho một triệu token vào, ra, ghi bộ nhớ đệm, đọc bộ nhớ đệm."""
    usd = sum(n * p for n, p in zip(tokens.values(), price, strict=True)) / 1_000_000
    return round(usd * float(os.environ.get("USD_VND", "27000")), 2)


def flat(content: str | list) -> str:
    """Kết quả công cụ thành một chuỗi."""
    return content if isinstance(content, str) else "\n".join(b.get("text", "") for b in content)


def raw(provider: str, value: object) -> dict:
    """Nguyên văn lượt trả lời của một bên. Phải gửi lại cho chính bên đó, và chỉ bên đó."""
    return {"type": "raw", "provider": provider, "value": value}


def mine(provider: str, content: str | list) -> object | None:
    return None if isinstance(content, str) else next((b["value"] for b in content if b["type"] == "raw" and b["provider"] == provider), None)
