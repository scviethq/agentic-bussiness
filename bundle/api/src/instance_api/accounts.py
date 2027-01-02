"""Tài khoản của người trong doanh nghiệp: đường dẫn đặt mật khẩu, phiên, bước hai. Người gọi tự mở và đóng giao dịch.

Một người là một dòng `registry.app_user`; ai đăng nhập được thì có thêm dòng `registry.account`. Người thử do "Chạy thử"
tạo ra không có dòng thứ hai, nên không bao giờ đăng nhập được.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from login import Box, check_password_rules, hash_password, hash_token, new_secret, new_token, used_step

IDLE, LIFETIME = timedelta(hours=12), timedelta(days=7)
SSO_LIFETIME = timedelta(hours=12)  # người bị khóa ở công ty thì chậm nhất nửa ngày sau không vào được nữa
HALF_LIFE = timedelta(minutes=10)  # đã đúng mật khẩu mà chưa xong bước hai
LINK_HOURS = 72
SEEN_EVERY = timedelta(minutes=1)
SSO_ONLY = "Doanh nghiệp yêu cầu đăng nhập bằng tài khoản công ty"


@dataclass(frozen=True)
class Person:
    id: str
    name: str
    email: str
    trial: bool
    is_admin: bool
    has_second_step: bool
    complete: bool = True  # phiên đã qua đủ các bước
    sso: bool = False  # vào bằng tài khoản công ty


def _now() -> datetime:
    return datetime.now(UTC)


def _one(c: sa.Connection, sql: str, **params) -> sa.RowMapping | None:
    return c.execute(sa.text(sql), params).mappings().one_or_none()


def add(c: sa.Connection, email: str, name: str, *, trial: bool = False, is_admin: bool = False) -> str | None:
    """Mã người mới. None: email đã có tài khoản."""
    user_id = str(uuid.uuid4())
    c.execute(sa.text("INSERT INTO registry.app_user (id, name, trial) VALUES (:i, :n, :t)"), {"i": user_id, "n": name, "t": trial})
    made = c.execute(sa.text("INSERT INTO registry.account (user_id, email, is_admin) VALUES (:i, :e, :a) ON CONFLICT (email) DO NOTHING RETURNING user_id"),
                     {"i": user_id, "e": email, "a": is_admin}).first()
    if made is None:
        c.execute(sa.text("DELETE FROM registry.app_user WHERE id = :i"), {"i": user_id})
        return None
    return user_id


def invite_admin(c: sa.Connection, email: str, name: str, token_hash: str) -> bool:
    """Lệnh từ Studio: tạo quản trị, hoặc cấp lại đường dẫn cho một quản trị. False: đường dẫn này đã dùng.
    Raise ValueError khi email là của một tài khoản thử."""
    row = _one(c, "SELECT a.user_id, u.trial FROM registry.account a JOIN registry.app_user u ON u.id = a.user_id WHERE a.email = :e FOR UPDATE", e=email)
    if row and row["trial"]:
        raise ValueError("Email này đang là tài khoản thử của doanh nghiệp, hãy dùng email khác")
    user_id = row["user_id"] if row else add(c, email, name, is_admin=True)
    c.execute(sa.text("UPDATE registry.account SET is_admin = true WHERE user_id = :u"), {"u": user_id})
    c.execute(sa.text("UPDATE registry.app_user SET active = true WHERE id = :u"), {"u": user_id})
    return _put_link(c, user_id, token_hash)


def issue_link(c: sa.Connection, user_id: str) -> str:
    token = new_token()
    _put_link(c, user_id, hash_token(token))
    return token


def _put_link(c: sa.Connection, user_id: str, token_hash: str) -> bool:
    c.execute(sa.text("DELETE FROM registry.password_link WHERE user_id = :u AND used_at IS NULL"), {"u": user_id})
    return c.execute(sa.text("INSERT INTO registry.password_link (token_hash, user_id, expires_at) VALUES (:h, :u, :t) ON CONFLICT DO NOTHING RETURNING 1"),
                     {"h": token_hash, "u": user_id, "t": _now() + timedelta(hours=LINK_HOURS)}).first() is not None


def lock_out(c: sa.Connection, user_id: str) -> None:
    c.execute(sa.text("UPDATE registry.app_user SET active = false WHERE id = :u"), {"u": user_id})
    c.execute(sa.text("DELETE FROM registry.login_session WHERE user_id = :u"), {"u": user_id})
    c.execute(sa.text("DELETE FROM registry.password_link WHERE user_id = :u AND used_at IS NULL"), {"u": user_id})


def redeem(c: sa.Connection, token: str, password: str) -> str | None:
    """Đặt mật khẩu, đóng phiên cũ, bỏ bước hai cũ (đường dẫn mới cũng là cách cứu khi mất điện thoại). Trả mã người dùng."""
    h = hash_token(token)
    row = _one(c, "SELECT l.user_id, a.email, u.active, l.used_at, l.expires_at FROM registry.password_link l JOIN registry.account a USING (user_id) "
                  "JOIN registry.app_user u ON u.id = a.user_id WHERE l.token_hash = :h FOR UPDATE", h=h)
    if row is None or row["used_at"] or row["expires_at"] <= _now() or not row["active"]:
        return None
    if not may_use_password(c, row["user_id"]):
        raise ValueError(SSO_ONLY)
    check_password_rules(password, row["email"])
    c.execute(sa.text("UPDATE registry.account SET password_hash = :p, totp_sealed = NULL, totp_step = NULL WHERE user_id = :u"),
              {"p": hash_password(password), "u": row["user_id"]})
    c.execute(sa.text("UPDATE registry.password_link SET used_at = now() WHERE token_hash = :h"), {"h": h})
    c.execute(sa.text("DELETE FROM registry.login_session WHERE user_id = :u"), {"u": row["user_id"]})
    return row["user_id"]


def may_use_password(c: sa.Connection, user_id: str) -> bool:
    """Khi doanh nghiệp bắt buộc tài khoản công ty, mật khẩu chỉ còn cho quản trị (để còn đường vào khi bên kia hỏng) và tài khoản thử."""
    return c.execute(sa.text("SELECT a.is_admin OR u.trial OR NOT EXISTS (SELECT 1 FROM registry.sso WHERE required) "
                             "FROM registry.account a JOIN registry.app_user u ON u.id = a.user_id WHERE a.user_id = :u"), {"u": user_id}).scalar_one()


# ---- phiên


def open_session(c: sa.Connection, user_id: str, *, complete: bool, sso: bool = False) -> str:
    now, token = _now(), new_token()
    c.execute(sa.text("DELETE FROM registry.login_session WHERE user_id = :u AND (last_seen_at <= :i OR created_at <= :l OR NOT complete AND created_at <= :h)"),
              {"u": user_id, "i": now - IDLE, "l": now - LIFETIME, "h": now - HALF_LIFE})
    c.execute(sa.text("INSERT INTO registry.login_session (token_hash, user_id, complete, sso, created_at, last_seen_at) VALUES (:h, :u, :c, :s, :n, :n)"),
              {"h": hash_token(token), "u": user_id, "c": complete, "s": sso, "n": now})
    return token


def whose(c: sa.Connection, token: str) -> Person | None:
    h, now = hash_token(token), _now()
    row = _one(c, "SELECT u.id, u.name, u.trial, a.email, a.is_admin, a.totp_sealed IS NOT NULL AS has_second_step, s.complete, s.sso, s.created_at, s.last_seen_at "
                  "FROM registry.login_session s JOIN registry.account a USING (user_id) JOIN registry.app_user u ON u.id = a.user_id "
                  "WHERE s.token_hash = :h AND u.active", h=h)
    if row is None or now - row["last_seen_at"] >= IDLE or now - row["created_at"] >= (SSO_LIFETIME if row["sso"] else LIFETIME) or not row["complete"] and now - row["created_at"] >= HALF_LIFE:
        return None
    if now - row["last_seen_at"] >= SEEN_EVERY:
        c.execute(sa.text("UPDATE registry.login_session SET last_seen_at = :n WHERE token_hash = :h"), {"n": now, "h": h})
    return Person(**{k: row[k] for k in Person.__dataclass_fields__})


def close_session(c: sa.Connection, token: str) -> None:
    c.execute(sa.text("DELETE FROM registry.login_session WHERE token_hash = :h"), {"h": hash_token(token)})


# ---- bước hai


def _about(user_id: str) -> str:
    return f"totp:{user_id}"


def check_code(c: sa.Connection, box: Box, user_id: str, code: str) -> bool:
    row = _one(c, "SELECT totp_sealed, totp_step FROM registry.account WHERE user_id = :u FOR UPDATE", u=user_id)
    secret = box.open(row["totp_sealed"], _about(user_id)) if row and row["totp_sealed"] else None
    step = used_step(secret, code, row["totp_step"]) if secret else None
    if step is None:
        return False
    c.execute(sa.text("UPDATE registry.account SET totp_step = :s WHERE user_id = :u"), {"s": step, "u": user_id})
    return True


def readable(c: sa.Connection, box: Box, user_id: str) -> bool:
    """Bí mật đang giữ còn mở được không. Khôi phục sang server khác thì không, và người này phải cài lại."""
    sealed = c.execute(sa.text("SELECT totp_sealed FROM registry.account WHERE user_id = :u"), {"u": user_id}).scalar_one()
    return sealed is not None and box.open(sealed, _about(user_id)) is not None


def offer_secret(box: Box, user_id: str) -> tuple[str, str]:
    """(bí mật để hiện, bản mã trang giữ hộ tới lúc xác nhận). Chưa ghi gì: bỏ dở thì không ai bị khóa ngoài."""
    secret = new_secret()
    return secret, box.seal(secret, f"cài:{_about(user_id)}")


def accept_secret(c: sa.Connection, box: Box, user_id: str, held: str, code: str) -> bool:
    try:
        secret = box.open(held, f"cài:{_about(user_id)}")
    except ValueError:
        return False
    step = used_step(secret, code, None) if secret else None
    if step is None:
        return False
    c.execute(sa.text("UPDATE registry.account SET totp_sealed = :s, totp_step = :n WHERE user_id = :u"),
              {"s": box.seal(secret, _about(user_id)), "n": step, "u": user_id})
    return True
