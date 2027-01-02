"""Đường vào cho trạm trên server của khách, và chỗ BA lấy lệnh cài.

Trạm luôn là bên gọi. Nó đưa khóa của nó ở header Authorization; Studio chỉ giữ mã băm.
"""
import asyncio
import hashlib
import importlib.resources
import re
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from control import audit
from control.api_common import Agent, CurrentUser, SessionDep, SiteOut, live_instance, load_business, require_user, site_out
from control.models import Errand, Instance, Server
from control.operations import lock_idle

CODE_LIVES = timedelta(hours=24)
ADDRESS = re.compile(r"https://[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?(:\d{1,5})?")
WAIT_SECONDS = 25  # nginx của Studio cắt ở 60


def hashed(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def clean_address(v: str) -> str:
    v = v.strip().rstrip("/").lower()
    if not ADDRESS.fullmatch(v):
        raise ValueError("Địa chỉ trang có dạng https://ten-may.cong-ty.vn, có thể kèm số cổng")
    return v


class SiteIn(BaseModel):
    address: str = Field(max_length=300)
    in_vietnam: bool

    _address = field_validator("address")(clean_address)

    @field_validator("in_vietnam")
    @classmethod
    def _country(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Server của khách phải đặt tại Việt Nam, vì dữ liệu cá nhân không được ra nước ngoài")
        return v


def new_site(session: Session, slug: str, name: str, site: SiteIn, default: Server) -> str:
    """Mỗi doanh nghiệp một server riêng của khách. Trả khóa của server."""
    key = f"khach-{slug}"
    session.add(Server(key=key, name=f"Server của {name}", driver="site", country="VN", address=site.address,
                       image_prefix=default.image_prefix))
    session.flush()
    return key


# ---- BA lấy lệnh cài ----

desk_router = APIRouter(prefix="/api/businesses/{slug}/site", dependencies=[Depends(require_user)])


def _site_of(session: Session, slug: str, user) -> tuple[uuid.UUID, Instance, Server]:
    business = load_business(session, slug, user, "operate")
    inst = live_instance(session, business)
    server = session.get(Server, inst.server_key, with_for_update=True)
    if server.driver != "site":
        raise HTTPException(409, "Doanh nghiệp này không chạy trên server của khách")
    return business.id, inst, server


class InstallOut(BaseModel):
    command: str
    expires_at: datetime


@desk_router.post("/install", status_code=201)
def install_command(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> InstallOut:
    """Lệnh cài, kèm một mã dùng một lần. Lấy lệnh mới thì mã cũ hết dùng được; trạm đang chạy không bị ảnh hưởng."""
    business_id, _, server = _site_of(session, slug, user)
    code = secrets.token_urlsafe(24)
    server.join_hash, server.join_expires_at = hashed(code), datetime.now(UTC) + CODE_LIVES
    audit.record(session, user.email, "site.install_command", business_id, {"server": server.key})
    session.commit()
    origin = request.app.state.settings.studio_origin
    return InstallOut(command=f"curl -fsSL {origin}/api/site/install.sh | sudo sh -s -- {code}",
                      expires_at=server.join_expires_at)


class AddressIn(BaseModel):
    address: str = Field(max_length=300)

    _address = field_validator("address")(clean_address)


@desk_router.put("/address")
def change_address(slug: str, body: AddressIn, session: SessionDep, user: CurrentUser) -> SiteOut:
    """Trạm nhận địa chỉ mới khi chạy lại lệnh cài."""
    business_id, inst, server = _site_of(session, slug, user)
    lock_idle(session, inst)
    audit.record(session, user.email, "site.address_changed", business_id, {"from": server.address, "to": body.address})
    server.address = body.address
    if inst.url is not None:
        inst.url = body.address
    session.commit()
    return site_out(server)


# ---- trạm gọi về ----

router = APIRouter(prefix="/api/site")


@router.get("/install.sh")
def install_script(session: SessionDep, request: Request) -> PlainTextResponse:
    """Không có bí mật gì trong này: mã cài đi ở tham số."""
    settings = request.app.state.settings
    server = session.get(Server, settings.default_server)
    script = importlib.resources.files("control").joinpath("install.sh").read_text(encoding="utf-8")
    for name, value in {"STUDIO": settings.studio_origin, "IMAGE": f"{server.image_prefix if server else 'agentic'}/site-agent",
                        "VERSION": settings.bundle_version}.items():
        script = script.replace(f"@@{name}@@", value)
    return PlainTextResponse(script, headers={"Cache-Control": "no-store"})


class JoinIn(BaseModel):
    code: str = Field(max_length=200)


@router.post("/join")
def join(body: JoinIn, session: SessionDep, request: Request) -> dict:
    """Đổi mã cài lấy khóa của trạm. Khóa cũ, nếu có, hết dùng được: mỗi doanh nghiệp chỉ một trạm."""
    keys = request.app.state.settings.signing_public_keys
    if not keys:
        raise HTTPException(503, "Studio chưa khai SIGNING_PUBLIC_KEYS cho api, nên chưa cài được server của khách")
    server = session.scalars(sa.select(Server).where(
        Server.join_hash == hashed(body.code), Server.join_expires_at > sa.func.now()).with_for_update()).one_or_none()
    if server is None:
        raise HTTPException(403, "Mã cài đã dùng hoặc đã hết hạn. Lấy lệnh cài mới trên Studio")
    token = secrets.token_urlsafe(32)
    server.join_hash = server.join_expires_at = None
    server.token_hash, server.seen_at = hashed(token), None
    audit.record(session, "site", "site.joined", session.scalar(sa.select(Instance.business_id).where(Instance.server_key == server.key)),
                 {"server": server.key})
    session.commit()
    return {"server": server.key, "token": token, "address": server.address, "image_prefix": server.image_prefix,
            "release_public_keys": keys}


def site(request: Request) -> str:
    """Khóa của server mà trạm đang gọi."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme == "Bearer" and token:
        with request.app.state.session_factory() as s:
            if key := s.scalar(sa.select(Server.key).where(Server.token_hash == hashed(token))):
                return key
    raise HTTPException(401, "Khóa của trạm không đúng. Nếu server này vừa được cài lại ở nơi khác thì trạm cũ hết dùng được")


Site = Annotated[str, Depends(site)]


def _seen(sessions, key: str, agent: Agent) -> None:
    with sessions.begin() as s:
        s.execute(sa.update(Server).where(Server.key == key).values(seen_at=sa.func.now(), agent=agent.model_dump(mode="json")))


def _take(sessions, key: str) -> dict | None:
    with sessions.begin() as s:
        oldest = (sa.select(Errand.id).where(Errand.server_key == key, Errand.taken_at.is_(None))
                  .order_by(Errand.created_at).limit(1).with_for_update(skip_locked=True).scalar_subquery())
        return s.scalar(sa.update(Errand).where(Errand.id == oldest)
                        .values(taken_at=sa.func.now(), beat_at=sa.func.now()).returning(Errand.signed))


@router.post("/next")
async def next_errand(key: Site, agent: Agent, request: Request) -> Any:
    """Chờ tới 25 giây rồi trả 204 nếu không có việc. Không giữ luồng nào trong lúc chờ."""
    sessions = request.app.state.session_factory
    await asyncio.to_thread(_seen, sessions, key, agent)
    until = time.monotonic() + request.app.state.site_wait_seconds
    while not await request.is_disconnected():
        if signed := await asyncio.to_thread(_take, sessions, key):
            return signed
        if time.monotonic() >= until:
            break
        await asyncio.sleep(0.5)
    return Response(status_code=204)


def _own(key: str, errand_id: uuid.UUID):
    return sa.update(Errand).where(Errand.id == errand_id, Errand.server_key == key, Errand.taken_at.is_not(None),
                                   Errand.done_at.is_(None))


def _must(changed) -> None:
    if changed.rowcount != 1:
        raise HTTPException(404, "Không còn ai chờ việc này")


@router.post("/errands/{errand_id}/beat", status_code=204)
def beat(errand_id: uuid.UUID, key: Site, session: SessionDep) -> None:
    _must(session.execute(_own(key, errand_id).values(beat_at=sa.func.now())))
    session.commit()


class Trouble(BaseModel):
    type: str = Field(max_length=60)
    reason: str = Field(max_length=2000)
    code: int | None = None


class ResultIn(BaseModel):
    value: Any = None
    error: Trouble | None = None


@router.post("/errands/{errand_id}/result", status_code=204)
def result(errand_id: uuid.UUID, key: Site, body: ResultIn, session: SessionDep) -> None:
    _must(session.execute(_own(key, errand_id).values(done_at=sa.func.now(), result=body.model_dump(exclude_none=True))))
    session.commit()
