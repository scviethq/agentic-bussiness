"""Mật khẩu, email và token ngẫu nhiên."""
import base64
import hashlib
import re
import secrets
import threading
import unicodedata

MIN_PASSWORD, MAX_PASSWORD = 12, 200
N, R, P = 2**15, 8, 3  # khoảng 0,3 giây và 32 MB trên server
# api có khoảng 40 luồng dùng chung cho mọi trang. Người lạ gửi dồn dập lệnh đăng nhập chỉ được giữ 8 luồng trong đó, 2 cái
# đang băm và 6 cái chờ; còn lại được bảo đợi ngay. Nhờ vậy trang của người khác không chậm theo và bộ nhớ không cạn.
_ROOM, _HASHING = threading.BoundedSemaphore(8), threading.BoundedSemaphore(2)
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+")


class Busy(Exception):
    """Đang có quá nhiều mật khẩu chờ băm. Chưa kiểm gì cả."""


def clean_email(raw: str) -> str:
    email = raw.strip().lower()
    if len(email) > 254 or not EMAIL_RE.fullmatch(email) or not email.isprintable():
        raise ValueError("Email không hợp lệ")
    return email


# ---- mật khẩu ----

def _normal(password: str) -> str:
    """Máy Mac có thể gửi chữ có dấu ở dạng tách rời: cùng một mật khẩu phải ra cùng một chuỗi ở mọi máy."""
    return unicodedata.normalize("NFC", password)


def check_password_rules(password: str, email: str) -> None:
    password = _normal(password)
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Mật khẩu cần ít nhất {MIN_PASSWORD} ký tự")
    if len(password) > MAX_PASSWORD:
        raise ValueError(f"Mật khẩu dài nhất {MAX_PASSWORD} ký tự")
    name = email.partition("@")[0]
    if len(name) >= 4 and name in password.lower():
        raise ValueError("Mật khẩu không được chứa tên trong email")


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    data = _normal(password).encode("utf-8", "surrogatepass")
    if not _ROOM.acquire(blocking=False):
        raise Busy
    try:
        with _HASHING:
            return hashlib.scrypt(data, salt=salt, n=n, r=r, p=p, maxmem=2**26)
    finally:
        _ROOM.release()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, N, R, P)
    return "$".join(["scrypt", str(N), str(R), str(P), *(base64.b64encode(x).decode() for x in (salt, digest))])


_NOBODY = "$".join(["scrypt", str(N), str(R), str(P), *(base64.b64encode(bytes(x)).decode() for x in (16, 64))])


def verify_password(password: str, stored: str | None) -> bool:
    """stored=None vẫn băm một lần, để thời gian trả lời không cho biết email có tài khoản hay không."""
    _, n, r, p, salt, digest = (stored or _NOBODY).split("$")
    found = _scrypt(password, base64.b64decode(salt), int(n), int(r), int(p))
    return secrets.compare_digest(found, base64.b64decode(digest)) and stored is not None


# ---- token ----

def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """CSDL chỉ giữ mã băm: đọc được CSDL cũng không vào được bằng phiên hay đường dẫn của ai."""
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()
