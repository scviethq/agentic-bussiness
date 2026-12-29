"""Đăng nhập, đăng xuất, đặt mật khẩu. Ba đường mở duy nhất của hệ thống nằm ở đây."""
import math
import threading
import time

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from control import accounts, audit
from control.api_common import CurrentUser, SessionDep, check_origin, cookie_name
from control.models import User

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
    name: str | None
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
    if accounts.verify_password(body.password, stored):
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
