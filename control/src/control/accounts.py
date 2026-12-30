"""Đường dẫn đặt mật khẩu và phiên đăng nhập của Studio. Người gọi tự commit. Không biết gì về HTTP."""
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from login import Box, Busy, check_password_rules, clean_email, hash_password, hash_token, new_secret, new_token, used_step, verify_password
from sqlalchemy.orm import Session

from control.models import LoginSession, PasswordLink, User

__all__ = ["Busy", "check_password_rules", "clean_email", "close_sessions", "hash_password", "issue_link", "lock_out", "open_session",
           "redeem_link", "session_user", "verify_password"]

IDLE, LIFETIME = timedelta(hours=12), timedelta(days=7)
HALF_LIFE = timedelta(minutes=10)  # đã đúng mật khẩu mà chưa xong bước hai
SEEN_EVERY = timedelta(minutes=1)


# ---- đường dẫn đặt mật khẩu ----

def issue_link(session: Session, user: User, *, hours: int = 72, now: datetime | None = None) -> str:
    """Trả token cho đường dẫn dùng một lần. Các đường dẫn trước của người này mất hiệu lực."""
    now = now or datetime.now(UTC)
    session.execute(sa.delete(PasswordLink).where(PasswordLink.user_id == user.id, PasswordLink.used_at.is_(None)))
    token = new_token()
    session.add(PasswordLink(token_hash=hash_token(token), user_id=user.id, expires_at=now + timedelta(hours=hours)))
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
    link = session.get(PasswordLink, hash_token(token))
    if link is None:
        return None
    # Khóa người trước, đường dẫn sau, cùng thứ tự với lock_out: ngược nhau thì hai lệnh cùng lúc chặn nhau và một lệnh hỏng.
    user = session.get(User, link.user_id, with_for_update=True, populate_existing=True)
    link = session.get(PasswordLink, link.token_hash, with_for_update=True, populate_existing=True)
    if link is None or link.used_at is not None or link.expires_at <= now or not user.active:
        return None
    check_password_rules(password, user.email)
    user.password_hash, link.used_at = hash_password(password), now
    user.totp_sealed = user.totp_step = None  # đường dẫn mới cũng là cách cứu khi mất điện thoại
    close_sessions(session, user=user)
    return user


# ---- phiên ----

def open_session(session: Session, user: User, now: datetime | None = None, *, complete: bool = True) -> str:
    now = now or datetime.now(UTC)
    session.execute(sa.delete(LoginSession).where(
        LoginSession.user_id == user.id,
        sa.or_(LoginSession.last_seen_at <= now - IDLE, LoginSession.created_at <= now - LIFETIME)))
    token = new_token()
    session.add(LoginSession(token_hash=hash_token(token), user_id=user.id, created_at=now, last_seen_at=now, complete=complete))
    session.flush()
    return token


def session_user(session: Session, token: str, now: datetime | None = None, *, half: bool = False) -> User | None:
    """`half`: nhận cả phiên mới qua được mật khẩu, chỉ dùng cho các đường của bước hai."""
    now = now or datetime.now(UTC)
    found = session.execute(
        sa.select(LoginSession, User).join(User, User.id == LoginSession.user_id)
        .where(LoginSession.token_hash == hash_token(token), User.active)).one_or_none()
    if found is None:
        return None
    login, user = found
    if now - login.last_seen_at >= IDLE or now - login.created_at >= LIFETIME:
        return None
    if not login.complete and (not half or now - login.created_at >= HALF_LIFE):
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
    which = LoginSession.user_id == user.id if user else LoginSession.token_hash == hash_token(token)
    session.execute(sa.delete(LoginSession).where(which))


# ---- bước hai ----

def _about(user: User) -> str:
    return f"totp:{user.id}"


def has_second_step(box: Box, user: User) -> bool:
    """Bí mật đang giữ còn mở được không. Đổi STUDIO_SECRET_KEY thì không, và mọi người phải cài lại."""
    return user.totp_sealed is not None and box.open(user.totp_sealed, _about(user)) is not None


def offer_secret(box: Box, user: User) -> tuple[str, str]:
    """(bí mật để hiện, bản mã trang giữ hộ tới lúc xác nhận). Chưa ghi gì: bỏ dở thì không ai bị khóa ngoài."""
    secret = new_secret()
    return secret, box.seal(secret, f"cài:{_about(user)}")


def pass_second_step(box: Box, user: User, code: str, held: str | None) -> bool:
    """Nhập mã, hoặc xác nhận lần cài đầu. Người gọi đã khóa dòng `user`."""
    if has_second_step(box, user):
        step = used_step(box.open(user.totp_sealed, _about(user)), code, user.totp_step)
    else:
        try:
            secret = box.open(held or "", f"cài:{_about(user)}")
        except ValueError:
            return False
        step = used_step(secret, code, None) if secret else None
        if step is not None:
            user.totp_sealed = box.seal(secret, _about(user))
    if step is None:
        return False
    user.totp_step = step
    return True
