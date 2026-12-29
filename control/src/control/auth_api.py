"""Đăng nhập, đăng xuất, đặt mật khẩu và quản lý tài khoản. Ba đường mở duy nhất của hệ thống nằm ở đây."""
import math
import threading
import time
import uuid

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError

from control import accounts, audit
from control.api_common import Admin, CurrentUser, SessionDep, check_origin, cookie_name, has_bad_char
from control.models import User
from control.users import link_url

WINDOW_SECONDS = 15 * 60
PER_EMAIL, PER_ADDRESS = 5, 30

router = APIRouter(prefix="/api", dependencies=[Depends(check_origin)])


class Attempts:
    """Đếm lần đăng nhập sai trong bộ nhớ: api chỉ chạy một tiến trình, khởi động lại thì đếm lại từ đầu.

    Khóa theo cặp email và địa chỉ, để người ngoài gõ sai không khóa được chủ tài khoản đang ngồi chỗ khác.
    """

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self._lock = threading.Lock()
        self._times: dict[tuple[str, ...], list[float]] = {}

    def start(self, email: str, address: str) -> int:
        """Ghi một lần thử, trước khi băm, để nhiều lần thử song song vẫn bị đếm. Trả số giây phải chờ, 0 là được thử."""
        with self._lock:
            now = self.clock()
            self._times = {k: kept for k, v in self._times.items()
                           if (kept := [t for t in v if t > now - WINDOW_SECONDS])}
            keys = {(email, address): PER_EMAIL, (address,): PER_ADDRESS}
            full = [self._times[k][-most] for k, most in keys.items() if len(self._times.get(k, [])) >= most]
            if full:
                return math.ceil(max(full) + WINDOW_SECONDS - now)
            for k in keys:
                self._times.setdefault(k, []).append(now)
            return 0

    def undo(self, email: str, address: str) -> None:
        """Lần thử vừa rồi chưa được kiểm mật khẩu, nên không tính."""
        with self._lock:
            for k in ((email, address), (address,)):
                if self._times.get(k):
                    self._times[k].pop()

    def succeeded(self, email: str, address: str) -> None:
        with self._lock:
            self._times.pop((email, address), None)
            if self._times.get((address,)):
                self._times[(address,)].pop()


def caller_address(request: Request) -> str:
    """nginx ghi X-Real-IP; api chỉ nghe trong mạng riêng nên không ai khác gửi được header này."""
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "")


class MeOut(BaseModel):
    email: str
    name: str
    is_admin: bool


class LoginIn(BaseModel):
    email: str = Field(max_length=1000)
    password: str = Field(max_length=1000)


class PasswordIn(BaseModel):
    token: str = Field(max_length=1000)
    password: str = Field(max_length=1000)


def me_out(user: User) -> MeOut:
    return MeOut(email=user.email, name=user.name, is_admin=user.is_admin)


def _cookie_options(request: Request) -> dict:
    secure = request.app.state.settings.studio_origin.startswith("https://")
    return {"key": cookie_name(request), "path": "/", "secure": secure, "httponly": True, "samesite": "strict"}


def _enter(session: SessionDep, user: User, request: Request, response: Response) -> MeOut:
    token = accounts.open_session(session, user)
    session.commit()
    response.set_cookie(value=token, max_age=int(accounts.LIFETIME.total_seconds()), **_cookie_options(request))
    return me_out(user)


@router.post("/login")
def login(body: LoginIn, session: SessionDep, request: Request, response: Response) -> MeOut:
    try:
        email = accounts.clean_email(body.email)
    except ValueError:
        email = ""  # vẫn đếm và vẫn băm như thường; không ghi chuỗi lạ vào nhật ký
    attempts, address = request.app.state.attempts, caller_address(request)
    if wait := attempts.start(email, address):
        raise HTTPException(429, f"Thử sai quá nhiều lần, hãy đợi {math.ceil(wait / 60)} phút rồi thử lại",
                            headers={"Retry-After": str(wait)})

    find = sa.select(User).where(User.email == email, User.active)
    user = session.scalars(find).one_or_none()
    stored = user.password_hash if user else None
    session.rollback()  # đừng giữ kết nối CSDL trong lúc băm
    try:
        right = accounts.verify_password(body.password, stored)
    except accounts.Busy:
        attempts.undo(email, address)
        raise
    if right:
        # Trong lúc băm, tài khoản có thể vừa bị khóa hoặc vừa đổi mật khẩu.
        user = session.scalars(find.where(User.password_hash == stored).with_for_update()
                               .execution_options(populate_existing=True)).one_or_none()
        if user is not None:
            attempts.succeeded(email, address)
            audit.record(session, user.email, "user.login", None, {})
            return _enter(session, user, request, response)
    if email:
        audit.record(session, email, "user.login_failed", None, {})
        session.commit()
    raise HTTPException(401, "Email hoặc mật khẩu không đúng")


@router.post("/logout", status_code=204)
def logout(user: CurrentUser, session: SessionDep, request: Request, response: Response) -> None:
    accounts.close_sessions(session, token=request.cookies[cookie_name(request)])
    session.commit()
    response.delete_cookie(**_cookie_options(request))


@router.get("/me")
def me(user: CurrentUser) -> MeOut:
    return me_out(user)


@router.post("/password")
def set_password(body: PasswordIn, session: SessionDep, request: Request, response: Response) -> MeOut:
    """Chỉ POST mới dùng đường dẫn: ứng dụng chat hay mở thử đường dẫn để xem trước."""
    try:
        user = accounts.redeem_link(session, body.token, body.password)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if user is None:
        raise HTTPException(410, "Đường dẫn đã dùng hoặc hết hạn, hãy xin quản trị đường dẫn mới")
    audit.record(session, user.email, "user.password_set", None, {})
    return _enter(session, user, request, response)


@router.get("/health")
def health(session: SessionDep) -> dict:
    session.execute(sa.text("SELECT 1"))
    return {"status": "ok"}


# ---- tài khoản, chỉ quản trị ----

class AccountOut(MeOut):
    id: uuid.UUID
    active: bool
    has_password: bool


class AccountIn(BaseModel):
    email: str
    name: str
    is_admin: bool = False

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return accounts.clean_email(v)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not 1 <= len(v) <= 120 or has_bad_char(v):
            raise ValueError("Tên phải dài từ 1 đến 120 ký tự, không xuống dòng")
        return v


class ActiveIn(BaseModel):
    active: bool


class LinkOut(BaseModel):
    link: str


class NewAccountOut(LinkOut):
    user: AccountOut


def account_out(user: User) -> AccountOut:
    return AccountOut(id=user.id, email=user.email, name=user.name, is_admin=user.is_admin, active=user.active,
                      has_password=user.password_hash is not None)


def _new_link(session: SessionDep, user: User, request: Request) -> str:
    return link_url(request.app.state.settings.studio_origin, accounts.issue_link(session, user))


def _locked(session: SessionDep, user_id: uuid.UUID) -> User:
    user = session.get(User, user_id, with_for_update=True)
    if user is None:
        raise HTTPException(404, "Không có tài khoản này")
    return user


@router.get("/users")
def list_users(admin: Admin, session: SessionDep) -> list[AccountOut]:
    return [account_out(u) for u in session.scalars(sa.select(User).order_by(User.email))]


@router.post("/users", status_code=201)
def create_user(admin: Admin, body: AccountIn, session: SessionDep, request: Request) -> NewAccountOut:
    user = User(email=body.email, name=body.name, is_admin=body.is_admin)
    session.add(user)
    try:
        session.flush()
    except IntegrityError as e:
        raise HTTPException(409, "Email này đã có tài khoản") from e
    link = _new_link(session, user, request)
    audit.record(session, admin.email, "user.invited", None, {"email": user.email, "is_admin": user.is_admin})
    session.commit()
    return NewAccountOut(user=account_out(user), link=link)


@router.post("/users/{user_id}/link")
def new_link(user_id: uuid.UUID, admin: Admin, session: SessionDep, request: Request) -> LinkOut:
    user = _locked(session, user_id)
    if not user.active:
        raise HTTPException(409, "Tài khoản đang bị khóa, hãy mở khóa trước")
    link = _new_link(session, user, request)
    audit.record(session, admin.email, "user.link_issued", None, {"email": user.email})
    session.commit()
    return LinkOut(link=link)


@router.patch("/users/{user_id}")
def set_active(user_id: uuid.UUID, body: ActiveIn, admin: Admin, session: SessionDep) -> AccountOut:
    # Khóa mọi dòng quản trị theo cùng một thứ tự: hai quản trị khóa nhau cùng lúc thì chỉ một người làm được.
    admins = session.scalars(sa.select(User).where(User.is_admin).order_by(User.id).with_for_update()).all()
    user = _locked(session, user_id)
    if user.active == body.active:
        return account_out(user)
    if body.active:
        user.active = True
    else:
        if user.is_admin and not any(a.active for a in admins if a.id != user.id):
            raise HTTPException(409, "Phải còn ít nhất một quản trị đang hoạt động")
        accounts.lock_out(session, user)
    audit.record(session, admin.email, "user.enabled" if body.active else "user.disabled", None, {"email": user.email})
    session.commit()
    return account_out(user)
