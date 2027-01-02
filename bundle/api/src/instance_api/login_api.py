"""Đăng nhập, bước hai, đặt mật khẩu. Chỉ các đường ở đây mở cho người chưa đăng nhập."""
import math
from typing import Literal

import sqlalchemy as sa
from engine.trace import audit
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from login import Busy, clean_email, qr_rows, setup_uri, verify_password
from pydantic import BaseModel, Field

from instance_api import accounts
from instance_api.accounts import Person
from instance_api.web import Db, Visitor, check_origin, cookie_name, cookie_options, set_cookie

router = APIRouter(prefix="/api", dependencies=[Depends(check_origin)])
TOO_MANY = "Thử sai quá nhiều lần, hãy đợi {} phút rồi thử lại"


class LoginIn(BaseModel):
    email: str = Field(max_length=1000)
    password: str = Field(max_length=1000)


class PasswordIn(BaseModel):
    token: str = Field(max_length=1000)
    password: str = Field(max_length=1000)


class CodeIn(BaseModel):
    code: str = Field(max_length=20)
    held: str | None = Field(None, max_length=1000)  # chỉ khi đang cài


class MeOut(BaseModel):
    name: str
    email: str
    business: str
    trial: bool
    is_admin: bool
    #: Còn phải làm gì trước khi vào: nhập mã, hoặc cài ứng dụng xác thực.
    next: Literal["code", "setup"] | None


class SetupOut(BaseModel):
    secret: str
    held: str
    qr: list[str]


def caller_address(request: Request) -> str:
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "")


def _me(request: Request, p: Person) -> MeOut:
    state = request.app.state
    next_ = None
    if not p.complete:
        with state.engine.connect() as c:
            next_ = "code" if accounts.readable(c, state.box, p.id) else "setup"
    return MeOut(name=p.name, email=p.email, business=state.settings.business_name, trial=p.trial, is_admin=p.is_admin, next=next_)


def _enter(request: Request, response: Response, user_id: str, *, second_step: bool, sso: bool = False) -> MeOut:
    with request.app.state.engine.begin() as c:
        token = accounts.open_session(c, user_id, complete=not second_step, sso=sso)
        person = accounts.whose(c, token)
    set_cookie(request, response, token)
    return _me(request, person)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response) -> MeOut:
    state = request.app.state
    try:
        email = clean_email(body.email)
    except ValueError:
        email = ""  # vẫn đếm và vẫn băm như thường
    address = caller_address(request)
    if wait := state.attempts.start(email, address):
        raise HTTPException(429, TOO_MANY.format(math.ceil(wait / 60)), headers={"Retry-After": str(wait)})
    find = sa.text("SELECT a.user_id, a.password_hash, a.is_admin FROM registry.account a JOIN registry.app_user u ON u.id = a.user_id WHERE a.email = :e AND u.active")
    with state.engine.connect() as c:
        row = c.execute(find, {"e": email}).mappings().one_or_none()
    stored = row["password_hash"] if row else None
    try:
        right = verify_password(body.password, stored)  # không giữ kết nối CSDL trong lúc băm
    except Busy:
        state.attempts.undo(email, address)
        raise
    with state.engine.begin() as c:
        now = c.execute(find, {"e": email}).mappings().one_or_none()  # trong lúc băm có thể vừa bị khóa hoặc đổi mật khẩu
        right = right and now is not None and now["password_hash"] == stored
        allowed = right and accounts.may_use_password(c, now["user_id"])
        if email:
            audit(c, now["user_id"] if now else email, "user.login" if allowed else "user.login_failed")
    if not right:
        raise HTTPException(401, "Email hoặc mật khẩu không đúng")
    state.attempts.succeeded(email, address)
    if not allowed:
        raise HTTPException(403, accounts.SSO_ONLY)
    return _enter(request, response, now["user_id"], second_step=now["is_admin"])


@router.get("/me")
def me(person: Visitor, request: Request) -> MeOut:
    return _me(request, person)


@router.post("/logout", status_code=204)
def logout(person: Visitor, c: Db, request: Request, response: Response) -> None:
    accounts.close_session(c, request.cookies[cookie_name(request)])
    response.delete_cookie(**cookie_options(request))


@router.post("/password")
def set_password(body: PasswordIn, request: Request, response: Response) -> MeOut:
    try:
        with request.app.state.engine.begin() as c:
            user_id = accounts.redeem(c, body.token, body.password)
            if user_id:
                audit(c, user_id, "user.password_set")
                is_admin = c.execute(sa.text("SELECT is_admin FROM registry.account WHERE user_id = :u"), {"u": user_id}).scalar_one()
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if user_id is None:
        raise HTTPException(410, "Đường dẫn đã dùng hoặc hết hạn, hãy xin đường dẫn mới")
    return _enter(request, response, user_id, second_step=is_admin)


@router.post("/second-step/setup")
def start_setup(person: Visitor, c: Db, request: Request) -> SetupOut:
    box = request.app.state.box
    if person.complete or accounts.readable(c, box, person.id):
        raise HTTPException(409, "Tài khoản này đã cài xác thực hai bước")
    secret, held = accounts.offer_secret(box, person.id)
    return SetupOut(secret=secret, held=held, qr=qr_rows(setup_uri(secret, person.email, request.app.state.settings.business_name)))


@router.post("/second-step")
def second_step(body: CodeIn, person: Visitor, request: Request, response: Response) -> MeOut:
    """Nhập mã, hoặc xác nhận lần cài đầu. Đúng thì đổi sang phiên mới, đủ quyền."""
    state = request.app.state
    if person.complete:
        return _me(request, person)
    address = caller_address(request)
    if wait := state.attempts.start(f"code:{person.id}", address):
        raise HTTPException(429, TOO_MANY.format(math.ceil(wait / 60)), headers={"Retry-After": str(wait)})
    with state.engine.begin() as c:
        c.execute(sa.text("SELECT 1 FROM registry.account WHERE user_id = :u FOR UPDATE"), {"u": person.id})
        ready = accounts.readable(c, state.box, person.id)
        ok = (accounts.check_code(c, state.box, person.id, body.code) if ready
              else body.held is not None and accounts.accept_secret(c, state.box, person.id, body.held, body.code))
        if ok:
            accounts.close_session(c, request.cookies[cookie_name(request)])
            if not ready:
                audit(c, person.id, "user.second_step_set")
    if not ok:
        raise HTTPException(422, "Mã không đúng hoặc đã dùng rồi, hãy chờ mã kế tiếp")
    state.attempts.succeeded(f"code:{person.id}", address)
    return _enter(request, response, person.id, second_step=False, sso=person.sso)
