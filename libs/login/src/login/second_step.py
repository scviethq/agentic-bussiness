"""Mã sáu số của ứng dụng xác thực (RFC 6238, SHA-1, 30 giây), và hộp mã hóa để cất bí mật của nó."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

import segno
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PERIOD, DIGITS = 30, 6


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    at = digest[-1] & 15
    return str((struct.unpack(">I", digest[at:at + 4])[0] & 0x7FFFFFFF) % 10**DIGITS).zfill(DIGITS)


def used_step(secret: str, typed: str, last: int | None, now: float | None = None) -> int | None:
    """Mã đúng thì trả số thứ tự của nó để người gọi ghi lại: mã đã dùng rồi thì không dùng lần hai.
    Nhận lệch một nhịp trước và sau, vì đồng hồ điện thoại có thể lệch."""
    typed = "".join(typed.split())
    if len(typed) != DIGITS or not (typed.isascii() and typed.isdigit()):
        return None
    current = int((time.time() if now is None else now) // PERIOD)
    for step in (current, current - 1, current + 1):
        if (last is None or step > last) and hmac.compare_digest(code_at(secret, step), typed):
            return step
    return None


def setup_uri(secret: str, account: str, issuer: str) -> str:
    name = quote(f"{issuer.replace(':', ' ')}:{account}")
    return f"otpauth://totp/{name}?secret={secret}&issuer={quote(issuer.replace(':', ' '))}"


def qr_rows(text: str) -> list[str]:
    """Mã QR thành các hàng '0' và '1' để trang tự vẽ, khỏi cần thư viện ở trình duyệt."""
    return ["".join(str(int(x)) for x in row) for row in segno.make(text, error="m", micro=False).matrix]


class Box:
    """Mã hóa bằng AES-256-GCM. `about` gắn vào bản mã: chép bản mã sang dòng khác thì không mở được."""

    def __init__(self, key: str):
        raw = base64.b64decode(key, validate=True)
        if len(raw) != 32:
            raise ValueError("Khóa phải dài 32 byte")
        self._aes = AESGCM(raw)
        self._mark = hmac.new(raw, b"lookup", hashlib.sha256).digest()  # khóa riêng, để mark() không nói gì về khóa mã hóa

    @staticmethod
    def new_key() -> str:
        return base64.b64encode(secrets.token_bytes(32)).decode()

    def seal(self, text: str, about: str) -> str:
        nonce = secrets.token_bytes(12)
        return base64.b64encode(nonce + self._aes.encrypt(nonce, text.encode(), about.encode())).decode()

    def mark(self, text: str) -> str:
        """Dấu cố định của một giá trị, để tìm lại nó mà không cần mở khóa. Không có khóa thì không dò ngược được."""
        return base64.b64encode(hmac.new(self._mark, text.encode(), hashlib.sha256).digest()[:16]).decode()

    def open(self, sealed: str, about: str) -> str | None:
        """None: mã hóa bằng khóa khác, ví dụ vừa khôi phục ở server khác."""
        raw = base64.b64decode(sealed)
        try:
            return self._aes.decrypt(raw[:12], raw[12:], about.encode()).decode()
        except InvalidTag:
            return None
