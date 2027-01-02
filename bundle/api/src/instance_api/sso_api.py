"""Đăng nhập bằng tài khoản công ty, và trang khai của quản trị.

Hai đường /start và /callback là trình duyệt tự đi tới, nên luôn trả lời bằng một lần chuyển trang. Lý do hỏng đi theo dạng mã
trong địa chỉ; câu chữ nằm ở trang đăng nhập, để không ai nhét được lời của mình vào đó.
"""
import json
import re
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

import sqlalchemy as sa
from adapters import SourceRefused
from engine.trace import audit
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from login import Box, Busy
from login.oidc import TENANT, Claimed, Provider, SsoDown, SsoMisset, SsoRefused
from pydantic import BaseModel, Field, SecretStr, model_validator

from instance_api import accounts
from instance_api.web import Admin, Db, check_origin, is_https, set_cookie

router = APIRouter(prefix="/api/sso", dependencies=[Depends(check_origin)])
BACK = "/api/sso/callback"
MINUTES = 10  # để gõ mật khẩu ở trang công ty
DOMAIN = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
PLACE = {"google": "domain", "microsoft": "tenant", "other": "url"}
_ROOM = threading.BoundedSemaphore(8)  # bên kia chậm thì không giữ hết luồng của api


@dataclass(frozen=True)
class Saved:
    row: dict
    provider: Provider | None  # None: khóa không mở được, ví dụ vừa khôi phục sang server khác


def _about(kind: str, place: str, client_id: str) -> str:
    return "sso:" + json.dumps([kind, place, client_id])


def load(c: sa.Connection, box: Box) -> Saved | None:
    row = c.execute(sa.text("SELECT * FROM registry.sso")).mappings().one_or_none()
    if row is None:
        return None
    secret = box.open(row["secret_sealed"], _about(row["kind"], row["place"], row["client_id"]))
    return Saved(dict(row), secret and Provider(row["kind"], row["client_id"], secret, **{PLACE[row["kind"]]: row["place"]}))


def _call(request: Request, work):
    """Gọi bên giữ tài khoản. Giữ lại lý do hỏng gần nhất cho trang của quản trị."""
    state = request.app.state
    if not _ROOM.acquire(blocking=False):
        raise Busy
    try:
        return work(state.oidc)
    except (SsoDown, SsoRefused, SourceRefused) as e:
        state.sso_problem = (datetime.now(UTC), str(e), not isinstance(e, SsoRefused) or isinstance(e, SsoMisset))  # cuối: hỏng với mọi người
        raise
    finally:
        _ROOM.release()


# ---- người đăng nhập


class Offer(BaseModel):
    on: bool
    kind: Literal["google", "microsoft", "other"] | None = None
    required: bool = False


@router.get("")
def offer(c: Db, request: Request) -> Offer:
    saved = load(c, request.app.state.box)
    return Offer(on=True, kind=saved.row["kind"], required=saved.row["required"]) if saved and saved.provider else Offer(on=False)


def _cookie(request: Request) -> dict:
    # Lax chứ không Strict: lúc quay lại, trình duyệt đang đi từ trang công ty sang.
    return {"key": "__Host-sso" if is_https(request) else "sso", "path": "/", "secure": is_https(request), "httponly": True, "samesite": "lax"}


def _out(request: Request, why: str) -> RedirectResponse:
    r = RedirectResponse(f"/#/dang-nhap/{why}", 303)
    r.delete_cookie(**_cookie(request))
    return r


@router.get("/start")
def start(request: Request, choose: bool = False) -> RedirectResponse:
    state = request.app.state
    with state.engine.connect() as c:
        saved = load(c, state.box)
    if not saved or not saved.provider:
        return _out(request, "tat")
    try:
        to, memo = _call(request, lambda oidc: oidc.start(saved.provider, saved.row["origin"] + BACK, choose=choose))
    except (SsoDown, Busy):
        return _out(request, "khong-goi-duoc")
    except (SsoRefused, SourceRefused):
        return _out(request, "khai-sai")
    r = RedirectResponse(to, 303)
    r.set_cookie(value=state.box.seal(json.dumps({**memo, "at": time.time(), "client": saved.row["client_id"]}), "sso-memo"), max_age=MINUTES * 60, **_cookie(request))
    return r


def _remembered(request: Request, client_id: str) -> dict | None:
    sealed = request.cookies.get(_cookie(request)["key"])
    try:
        memo = json.loads(request.app.state.box.open(sealed, "sso-memo") or "null") if sealed else None
    except ValueError:
        return None
    return memo if memo and memo["client"] == client_id and 0 <= time.time() - memo["at"] <= MINUTES * 60 else None


@router.get("/callback")
def callback(request: Request, state: str = "", code: str = "", error: str = "") -> RedirectResponse:
    app = request.app.state
    with app.engine.connect() as c:
        saved = load(c, app.box)
    if not saved or not saved.provider:
        return _out(request, "tat")
    memo = _remembered(request, saved.row["client_id"])
    # Lần này phải do chính trình duyệt này bắt đầu: nếu không, người khác gửi được một đường dẫn để ta vào nhầm tài khoản của họ.
    if memo is None or not secrets.compare_digest(memo["state"].encode(), state.encode()):
        return _out(request, "het-han")
    if error or not code:
        return _out(request, "thoi" if error == "access_denied" else "khong-nhan")
    try:
        claimed = _call(request, lambda oidc: oidc.finish(saved.provider, saved.row["origin"] + BACK, memo, code))
    except (SsoDown, Busy):
        return _out(request, "khong-goi-duoc")
    except (SsoRefused, SourceRefused):
        return _out(request, "khong-nhan")
    with app.engine.begin() as c:
        user_id, why = _whose(c, saved.row["client_id"], claimed)
        if why:
            audit(c, claimed.email, "user.login_failed", sso=True, why=why)
            return _out(request, why)
        audit(c, user_id, "user.login", sso=True)
        is_admin = c.execute(sa.text("SELECT is_admin FROM registry.account WHERE user_id = :u"), {"u": user_id}).scalar_one()
        token = accounts.open_session(c, user_id, complete=not is_admin, sso=True)
    app.sso_problem = None
    r = _out(request, "xong")
    set_cookie(request, r, token)
    return r


def _whose(c: sa.Connection, client_id: str, who: Claimed) -> tuple[str | None, str | None]:
    """(mã người dùng, lý do từ chối)"""
    if c.execute(sa.text("SELECT client_id FROM registry.sso FOR SHARE")).scalar() != client_id:
        return None, "het-han"  # quản trị vừa đổi khai báo trong lúc người này đang gõ mật khẩu
    find = "SELECT a.user_id, u.active, u.trial, l.subject FROM registry.account a JOIN registry.app_user u ON u.id = a.user_id LEFT JOIN registry.sso_link l ON l.user_id = a.user_id WHERE "
    row = (c.execute(sa.text(find + "l.subject = :s FOR UPDATE OF a"), {"s": who.subject}).mappings().one_or_none()
           or c.execute(sa.text(find + "a.email = :e FOR UPDATE OF a"), {"e": who.email}).mappings().one_or_none())
    if row is None or row["trial"]:
        return None, "chua-them"
    if not row["active"]:
        return None, "bi-khoa"
    # Đọc lại sau khi đã giữ dòng tài khoản: hai lần đăng nhập đầu tiên cùng lúc thì lần sau thấy mã lần trước vừa ghi.
    linked = c.execute(sa.text("SELECT subject FROM registry.sso_link WHERE user_id = :u"), {"u": row["user_id"]}).scalar()
    if linked is None:
        c.execute(sa.text("INSERT INTO registry.sso_link (user_id, subject) VALUES (:u, :s)"), {"u": row["user_id"], "s": who.subject})
    elif linked != who.subject:
        return None, "nguoi-khac"  # email cũ nay thuộc về người khác ở công ty
    return row["user_id"], None


# ---- quản trị


class SetupIn(BaseModel):
    kind: Literal["google", "microsoft", "other"]
    place: str = Field(max_length=300)
    client_id: str = Field(min_length=1, max_length=300)
    secret: SecretStr | None = Field(None, max_length=1000)  # trống: giữ khóa cũ, chỉ khi ba ô trên không đổi

    @model_validator(mode="after")
    def _place(self):
        place = self.place.strip()
        if self.kind == "google":
            place = place.lower().removeprefix("@")
            if not DOMAIN.fullmatch(place):
                raise ValueError("Tên miền công ty không đúng, ví dụ cong-ty.vn")
        elif self.kind == "microsoft":
            place = place.lower()
            if not TENANT.fullmatch(place):
                raise ValueError("Mã thư mục phải có dạng 8-4-4-4-12 ký tự, lấy ở trang Overview của ứng dụng")
        else:
            place = place.removesuffix("/.well-known/openid-configuration")
            try:
                parts = urlsplit(place)
                ok = parts.scheme in ("https", "http") and parts.hostname and not parts.query and not parts.fragment and "@" not in parts.netloc and parts.port != 0
            except ValueError:
                ok = False
            if not ok:
                raise ValueError("Địa chỉ không đúng, ví dụ https://dang-nhap.cong-ty.vn")
        self.place, self.client_id = place, self.client_id.strip()
        if not self.client_id or any(ord(ch) < 33 or ord(ch) > 126 for ch in self.client_id):
            raise ValueError("Mã ứng dụng không đúng")
        return self


class SetupOut(BaseModel):
    kind: Literal["google", "microsoft", "other"] | None = None
    place: str = ""
    client_id: str = ""
    set_at: datetime | None = None
    secret_lost: bool = False
    required: bool = False
    linked: int = 0
    back: str  # địa chỉ phải khai ở bên kia
    moved: bool = False  # trang nay ở địa chỉ khác với lúc khai
    problem: str | None = None
    problem_at: datetime | None = None


def _here(request: Request) -> str:
    return f"{'https' if is_https(request) else request.url.scheme}://{request.headers['host']}"


def _setup(c: sa.Connection, request: Request) -> SetupOut:
    saved, here = load(c, request.app.state.box), _here(request)
    if saved is None:
        return SetupOut(back=here + BACK)
    at, why, _ = request.app.state.sso_problem or (None, None, None)
    return SetupOut(**{k: saved.row[k] for k in ("kind", "place", "client_id", "set_at", "required")}, secret_lost=saved.provider is None, back=here + BACK,
                    linked=c.execute(sa.text("SELECT count(*) FROM registry.sso_link")).scalar_one(), moved=saved.row["origin"] != here, problem=why, problem_at=at)


@router.get("/setup")
def setup(admin: Admin, c: Db, request: Request) -> SetupOut:
    return _setup(c, request)


@router.put("/setup")
def save(body: SetupIn, admin: Admin, request: Request) -> SetupOut:
    """Hỏi thử bên kia rồi mới lưu. Khóa chỉ biết đúng hay sai khi có người đăng nhập thật."""
    state, secret = request.app.state, body.secret.get_secret_value().strip() if body.secret else ""
    with state.engine.connect() as c:
        old = load(c, state.box)
    same = old is not None and (old.row["kind"], old.row["place"], old.row["client_id"]) == (body.kind, body.place, body.client_id)
    if not secret:
        if not same or old.provider is None:
            raise HTTPException(422, "Hãy nhập khóa ứng dụng. Đổi bên đăng nhập, địa chỉ hay mã ứng dụng thì phải nhập lại khóa")
        secret = old.provider.client_secret
    provider = Provider(body.kind, body.client_id, secret, **{PLACE[body.kind]: body.place})
    try:
        _call(request, lambda oidc: oidc.discover(provider))
    except SsoDown as e:
        raise HTTPException(503, str(e)) from e
    except (SsoRefused, SourceRefused) as e:
        raise HTTPException(422, str(e)) from e
    with state.engine.begin() as c:
        c.execute(sa.text("LOCK TABLE registry.sso IN SHARE ROW EXCLUSIVE MODE"))
        c.execute(sa.text("INSERT INTO registry.sso (kind, place, client_id, secret_sealed, origin) VALUES (:k, :p, :i, :s, :o) ON CONFLICT (one) DO UPDATE SET "
                          "kind = :k, place = :p, client_id = :i, secret_sealed = :s, origin = :o, set_at = now(), required = registry.sso.required AND :same"),
                  {"k": body.kind, "p": body.place, "i": body.client_id, "s": state.box.seal(secret, _about(body.kind, body.place, body.client_id)), "o": _here(request), "same": same})
        if not same:
            _forget_everyone(c, admin.id)  # mã người dùng chỉ có nghĩa với đúng bên và ứng dụng đã cấp nó
        audit(c, admin.id, "sso.saved", kind=body.kind, place=body.place, client_id=body.client_id, new_secret=bool(body.secret))
        state.sso_problem = None
        return _setup(c, request)


def _forget_everyone(c: sa.Connection, but: str) -> None:
    """but: quản trị đang bấm, khỏi bị đăng xuất giữa chừng."""
    c.execute(sa.text("DELETE FROM registry.sso_link"))
    c.execute(sa.text("DELETE FROM registry.login_session WHERE sso AND user_id <> :u"), {"u": but})


class Required(BaseModel):
    on: bool


@router.post("/required")
def require(body: Required, admin: Admin, c: Db, request: Request) -> SetupOut:
    now = _setup(c, request)
    if now.kind is None:
        raise HTTPException(409, "Chưa khai tài khoản công ty")
    if body.on and (now.secret_lost or not now.linked):
        raise HTTPException(409, "Phải có ít nhất một người đăng nhập được bằng tài khoản công ty rồi mới bắt buộc mọi người")
    c.execute(sa.text("UPDATE registry.sso SET required = :on"), {"on": body.on})
    if body.on:
        c.execute(sa.text("DELETE FROM registry.login_session s USING registry.account a, registry.app_user u "
                          "WHERE a.user_id = s.user_id AND u.id = s.user_id AND NOT s.sso AND NOT a.is_admin AND NOT u.trial"))
    audit(c, admin.id, "sso.required", on=body.on)
    return _setup(c, request)


@router.delete("/setup")
def remove(admin: Admin, c: Db, request: Request) -> SetupOut:
    if c.execute(sa.text("DELETE FROM registry.sso RETURNING 1")).first():
        _forget_everyone(c, admin.id)
        audit(c, admin.id, "sso.removed")
    request.app.state.sso_problem = None
    return _setup(c, request)
