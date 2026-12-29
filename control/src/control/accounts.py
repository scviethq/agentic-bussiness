"""Mật khẩu, đường dẫn đặt mật khẩu và phiên đăng nhập. Người gọi tự commit. Không biết gì về HTTP."""
import base64
import hashlib
import re
import secrets
import threading
import unicodedata
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.orm import Session

from control.models import LoginSession, PasswordLink, User

MIN_PASSWORD, MAX_PASSWORD = 12, 200
N, R, P = 2**15, 8, 3  # khoảng 0,3 giây và 32 MB trên server
# api có khoảng 40 luồng dùng chung cho mọi trang. Người lạ gửi dồn dập lệnh đăng nhập chỉ được giữ 8 luồng trong đó, 2 cái
# đang băm và 6 cái chờ; còn lại được bảo đợi ngay. Nhờ vậy trang của người khác không chậm theo và bộ nhớ không cạn.
_ROOM, _HASHING = threading.BoundedSemaphore(8), threading.BoundedSemaphore(2)
IDLE, LIFETIME = timedelta(hours=12), timedelta(days=7)
SEEN_EVERY = timedelta(minutes=1)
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


# ---- đường dẫn đặt mật khẩu ----

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()


def issue_link(session: Session, user: User, *, hours: int = 72, now: datetime | None = None) -> str:
    """Trả token cho đường dẫn dùng một lần. Các đường dẫn trước của người này mất hiệu lực."""
    now = now or datetime.now(UTC)
    session.execute(sa.delete(PasswordLink).where(PasswordLink.user_id == user.id, PasswordLink.used_at.is_(None)))
    token = secrets.token_urlsafe(32)
    session.add(PasswordLink(token_hash=_hash_token(token), user_id=user.id, expires_at=now + timedelta(hours=hours)))
    session.flush()
    return token


def lock_out(session: Session, user: User) -> None:
    """Khóa tài khoản: đóng mọi phiên và hủy đường dẫn chưa dùng, để mở khóa sau này không làm chúng sống lại."""
    user.active = False
    close_sessions(session, user=user)
    session.execute(sa.delete(PasswordLink).where(PasswordLink.user_id == user.id, PasswordLink.used_at.is_(None)))


def redeem_link(session: Session, token: str, password: str, now: datetime | None = None) -> User | None:
    """Đặt mật khẩu và đóng mọi phiên cũ. None: đường dẫn sai, đã dùng, hết hạn, hoặc tài khoản bị khóa.

    Mật khẩu không đạt thì raise ValueError và đường dẫn vẫn dùng được.
    """
    now = now or datetime.now(UTC)
    link = session.get(PasswordLink, _hash_token(token))
    if link is None:
        return None
    # Khóa người trước, đường dẫn sau, cùng thứ tự với lock_out: ngược nhau thì hai lệnh cùng lúc chặn nhau và một lệnh hỏng.
    user = session.get(User, link.user_id, with_for_update=True, populate_existing=True)
    link = session.get(PasswordLink, link.token_hash, with_for_update=True, populate_existing=True)
    if link is None or link.used_at is not None or link.expires_at <= now or not user.active:
        return None
    check_password_rules(password, user.email)
    user.password_hash, link.used_at = hash_password(password), now
    close_sessions(session, user=user)
    return user


# ---- phiên ----

def open_session(session: Session, user: User, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    session.execute(sa.delete(LoginSession).where(
        LoginSession.user_id == user.id,
        sa.or_(LoginSession.last_seen_at <= now - IDLE, LoginSession.created_at <= now - LIFETIME)))
    token = secrets.token_urlsafe(32)
    session.add(LoginSession(token_hash=_hash_token(token), user_id=user.id, created_at=now, last_seen_at=now))
    session.flush()
    return token


def session_user(session: Session, token: str, now: datetime | None = None) -> User | None:
    now = now or datetime.now(UTC)
    found = session.execute(
        sa.select(LoginSession, User).join(User, User.id == LoginSession.user_id)
        .where(LoginSession.token_hash == _hash_token(token), User.active)).one_or_none()
    if found is None:
        return None
    login, user = found
    if now - login.last_seen_at >= IDLE or now - login.created_at >= LIFETIME:
        return None
    if now - login.last_seen_at >= SEEN_EVERY:
        seen = session.execute(sa.update(LoginSession).where(LoginSession.token_hash == login.token_hash)
                               .values(last_seen_at=now))
        if seen.rowcount == 0:  # vừa bị đóng, ví dụ tài khoản vừa bị khóa
            return None
    return user


def close_sessions(session: Session, *, user: User | None = None, token: str | None = None) -> None:
    if (user is None) == (token is None):
        raise TypeError("Cần đúng một trong user hoặc token")
    which = LoginSession.user_id == user.id if user else LoginSession.token_hash == _hash_token(token)
    session.execute(sa.delete(LoginSession).where(which))
