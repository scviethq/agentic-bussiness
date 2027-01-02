import asyncio
import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractAsyncContextManager, asynccontextmanager

import blueprint
import sqlalchemy as sa
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from login import Attempts, Box
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from temporalio.client import Client

from control import accounts, assist, assist_api, audit, auth_api, catalog, config_api, design_api, lifecycle_api, site_api, template_api, templates, watch_api
from control.api_common import (
    BusinessOut,
    CurrentUser,
    SessionDep,
    business_out,
    has_bad_char,
    has_run,
    live_instance,
    load_business,
    require_user,
    start_after_commit,
)
from control.db import make_engine, make_session_factory
from control.models import Business, BusinessMember, Draft, Instance, Server, User
from control.operations import begin_operation, lock_idle
from control.provisioning import reconcile
from control.provisioning.starter import ProvisionStarter, TemporalStarter
from control.settings import Settings

log = logging.getLogger(__name__)

SLUG_RE = re.compile(r"[a-z][a-z0-9-]{1,30}[a-z0-9]")
RESERVED_SLUGS = {"www", "api", "admin", "studio", "control", "app", "coolify", "traefik"}
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class BusinessIn(BaseModel):
    name: str
    slug: str
    admin_email: str | None = None
    #: Mẫu ngành. Có mẫu thì loại hình và phân hệ lấy theo mẫu, sửa sau ở trang thiết kế.
    template: str | None = Field(None, max_length=60)
    business_types: list[str] = []
    modules: list[str] = []
    server: str | None = None
    #: Chạy trên server của khách. Có thì không chọn `server`.
    site: site_api.SiteIn | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not 1 <= len(v) <= 120:
            raise ValueError("Tên doanh nghiệp phải dài từ 1 đến 120 ký tự")
        if has_bad_char(v):
            raise ValueError("Tên doanh nghiệp có ký tự không hợp lệ")
        return v

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        if not SLUG_RE.fullmatch(v):
            raise ValueError("Tên miền con chỉ gồm chữ thường không dấu, số và dấu gạch, dài 3–32 ký tự, "
                             "bắt đầu bằng chữ và không kết thúc bằng dấu gạch")
        if v in RESERVED_SLUGS:
            raise ValueError("Tên miền con này dành riêng cho hệ thống")
        return v

    @field_validator("admin_email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        if v is not None and (not EMAIL_RE.fullmatch(v.strip()) or has_bad_char(v.strip())):
            raise ValueError("Email quản trị không hợp lệ")
        return v.strip() if v else None

    @field_validator("business_types", "modules")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("Có mục bị chọn hai lần")
        return v

    @model_validator(mode="after")
    def _start(self):
        if self.template is None and not (self.business_types and self.modules):
            raise ValueError("Hãy chọn mẫu ngành, hoặc chọn ít nhất một loại hình kinh doanh và một phân hệ")
        if self.template is not None and (self.business_types or self.modules):
            raise ValueError("Đã chọn mẫu ngành thì không chọn riêng loại hình và phân hệ")
        if self.site is not None and self.server is not None:
            raise ValueError("Đã chọn server của khách thì không chọn server khác")
        return self


router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])


@router.get("/catalog")
def get_catalog(session: SessionDep) -> dict:
    return {"business_types": catalog.business_types(session), "module_types": catalog.module_types(session)}


@router.get("/catalog/design")
def get_design_catalog() -> dict:
    return catalog.for_design()


@router.get("/servers")
def list_servers(session: SessionDep, request: Request) -> list[dict]:
    default = request.app.state.settings.default_server
    return [{"key": s.key, "name": s.name, "country": s.country, "is_default": s.key == default}
            for s in session.scalars(sa.select(Server).where(Server.driver != "site").order_by(Server.key))]


@router.post("/businesses", status_code=201)
def create_business(body: BusinessIn, session: SessionDep, user: CurrentUser, request: Request) -> BusinessOut:
    settings: Settings = request.app.state.settings
    known_types = {x["key"] for x in catalog.business_types(session)}
    prefixes = catalog.module_prefixes(session)
    if unknown := [t for t in body.business_types if t not in known_types]:
        raise HTTPException(422, f"Loại hình kinh doanh không có trong danh mục: {', '.join(unknown)}")
    if unknown := [m for m in body.modules if m not in prefixes]:
        raise HTTPException(422, f"Phân hệ không có trong danh mục: {', '.join(unknown)}")

    server_key = body.server or settings.default_server
    chosen = session.get(Server, server_key)
    if chosen is None or chosen.driver == "site":
        raise HTTPException(422, f"Không có server {server_key}")

    template = templates.find(body.template)
    if body.template is not None and template is None:
        raise HTTPException(422, "Không có mẫu ngành này")
    doc = template.fill(body.name) if template else catalog.initial_draft(body.name, body.business_types, body.modules, prefixes)
    if problems := blueprint.validate(doc):
        raise HTTPException(422, {"message": "Bản nháp không hợp lệ", "problems": [p.to_dict() for p in problems]})

    business = Business(slug=body.slug, name=body.name, admin_email=body.admin_email)
    session.add(business)
    try:
        session.flush()
    except IntegrityError as e:
        session.rollback()
        if getattr(getattr(e.orig, "diag", None), "constraint_name", None) == "business_slug_key":
            raise HTTPException(409, "Tên miền con này đã được dùng") from e
        raise
    if body.site:
        server_key = site_api.new_site(session, body.slug, body.name, body.site, chosen)
    session.add(Draft(business_id=business.id, doc=doc, schema_version=doc["schema_version"], revision=1, removed=[],
                      **template_api.link(template)))
    session.add(Instance(business_id=business.id, environment="live", status="draft", server_key=server_key,
                         bundle_version=settings.bundle_version))
    session.add(BusinessMember(user_id=user.id, business_id=business.id, can_edit=True, can_publish=True,
                               can_operate=True))
    audit.record(session, user.email, "business.created", business.id,
                 {"slug": body.slug, "name": body.name, "business_types": body.business_types,
                  "modules": body.modules, "server": server_key, **template_api.link(template)})
    session.commit()
    return business_out(session, business, request.app.state.settings, user)


@router.get("/businesses")
def list_businesses(session: SessionDep, user: CurrentUser, request: Request) -> list[BusinessOut]:
    mine = sa.select(Business).order_by(Business.created_at, Business.slug)
    if not user.is_admin:
        mine = mine.where(Business.id.in_(
            sa.select(BusinessMember.business_id).where(BusinessMember.user_id == user.id)))
    return [business_out(session, b, request.app.state.settings, user) for b in session.scalars(mine)]


@router.get("/businesses/{slug}")
def get_business(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> BusinessOut:
    return business_out(session, load_business(session, slug, user), request.app.state.settings, user)


class MemberOut(BaseModel):
    email: str
    name: str


class MembersIn(BaseModel):
    add: list[str] = Field(default=[], max_length=200)
    remove: list[str] = Field(default=[], max_length=200)


def _members(session: Session, business: Business) -> list[User]:
    return list(session.scalars(sa.select(User).join(BusinessMember, BusinessMember.user_id == User.id)
                                .where(BusinessMember.business_id == business.id).order_by(User.email)))


@router.get("/businesses/{slug}/members")
def get_members(slug: str, session: SessionDep, user: CurrentUser) -> list[MemberOut]:
    return [MemberOut(email=u.email, name=u.name) for u in _members(session, load_business(session, slug, user))]


@router.patch("/businesses/{slug}/members")
def change_members(slug: str, body: MembersIn, session: SessionDep, user: CurrentUser) -> list[MemberOut]:
    """Chỉ nhận phần thay đổi, không nhận cả danh sách: danh sách trên một trang mở từ trước có thể đã cũ, ghi đè bằng nó
    là cho người vừa bị bỏ vào lại. Người mới được đủ ba quyền; người đang có giữ nguyên quyền của mình.
    """
    # Khóa trước rồi mới kiểm quyền: trong lúc chờ, chính người gọi có thể vừa bị bỏ ra.
    session.execute(sa.select(Business.id).where(Business.slug == slug).with_for_update())
    business = load_business(session, slug, user, "operate")
    try:
        add, remove = ({accounts.clean_email(e) for e in emails} for emails in (body.add, body.remove))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    found = {u.email: u for u in session.scalars(sa.select(User).where(User.email.in_(add)))}
    if unknown := sorted(add - set(found)):
        raise HTTPException(422, f"Chưa có tài khoản: {', '.join(unknown)}")
    before = {u.email: u for u in _members(session, business)}
    added, removed = sorted(add - set(before)), sorted((remove - add) & set(before))
    if len(before) + len(added) == len(removed):
        raise HTTPException(422, "Phải còn ít nhất một người tham gia")
    if added or removed:
        session.execute(sa.delete(BusinessMember).where(
            BusinessMember.business_id == business.id, BusinessMember.user_id.in_([before[e].id for e in removed])))
        session.add_all(BusinessMember(user_id=found[e].id, business_id=business.id, can_edit=True, can_publish=True,
                                       can_operate=True) for e in added)
        audit.record(session, user.email, "business.members_changed", business.id, {"added": added, "removed": removed})
        session.commit()
    return [MemberOut(email=u.email, name=u.name) for u in _members(session, business)]


@router.post("/businesses/{slug}/retry", status_code=202)
def retry(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> BusinessOut:
    business = load_business(session, slug, user, "operate")
    inst = live_instance(session, business)
    lock_idle(session, inst)
    if inst.status != "error":
        raise HTTPException(409, "Chỉ thử lại được khi bản chạy đang lỗi")
    previous = inst.status_reason
    begin_operation(session, inst, "provision", allowed={"error"})
    if not has_run(session, inst):
        # Chưa có dữ liệu gì: dùng bản mới nhất, nếu không sẽ kẹt mãi ở một phiên bản hỏng.
        inst.bundle_version = request.app.state.settings.bundle_version
    audit.record(session, user.email, "instance.retried", business.id,
                 {"instance_id": str(inst.id), "previous_reason": previous})
    session.commit()
    start_after_commit(request, inst)
    return business_out(session, business, request.app.state.settings, user)


def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Như mặc định của FastAPI nhưng không trả lại giá trị đã gửi: nó có thể chứa ký tự không mã hóa được."""
    return JSONResponse({"detail": [{k: e[k] for k in ("type", "loc", "msg")} for e in exc.errors()]}, 422)


def busy(request: Request, exc: accounts.Busy) -> JSONResponse:
    return JSONResponse({"detail": "Đang có quá nhiều người đăng nhập cùng lúc, hãy thử lại sau vài giây"}, 503,
                        headers={"Retry-After": "5"})


LifespanHook = Callable[[FastAPI], AbstractAsyncContextManager[None]]


def create_app(settings: Settings, starter: ProvisionStarter | None,
               lifespan_hook: LifespanHook | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings.database_url)
        app.state.engine = engine
        app.state.session_factory = make_session_factory(engine)
        app.state.settings = settings
        app.state.starter = starter
        app.state.attempts = Attempts()
        app.state.site_wait_seconds = site_api.WAIT_SECONDS
        app.state.box = Box(settings.studio_secret_key) if settings.studio_secret_key else None
        app.state.ai = assist.Gateway(settings.ai_url)
        app.state.assist_pool = ThreadPoolExecutor(4, thread_name_prefix="assist")
        try:
            assist_api.give_up(app.state.session_factory)
        except Exception:
            log.warning("Chưa dọn được các câu hỏi trợ lý bị ngắt", exc_info=True)
        try:
            if lifespan_hook is None:
                yield
            else:
                async with lifespan_hook(app):
                    yield
        finally:
            app.state.assist_pool.shutdown(wait=False, cancel_futures=True)
            engine.dispose()

    app = FastAPI(title="Control plane", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_exception_handler(RequestValidationError, invalid_input)
    app.add_exception_handler(accounts.Busy, busy)
    app.include_router(auth_api.router)
    app.include_router(router)
    app.include_router(lifecycle_api.router)
    app.include_router(design_api.router)
    app.include_router(config_api.router)
    app.include_router(assist_api.router)
    app.include_router(watch_api.router)
    app.include_router(site_api.desk_router)
    app.include_router(site_api.router)
    app.include_router(template_api.listing)
    app.include_router(template_api.router)
    return app


RECONCILE_EVERY_SECONDS = 60


class _TemporalUnavailable:
    def start(self, *args) -> None:
        raise ConnectionError("Chưa kết nối được Temporal")

    start_fleet = list_backups = ask = start


def build_app() -> FastAPI:
    """Điểm vào cho uvicorn --factory: Settings từ môi trường, Temporal nối trong lifespan, bộ quét mỗi 60 giây."""
    settings = Settings()

    async def connect(app: FastAPI) -> None:
        try:
            app.state.starter = TemporalStarter(await Client.connect(settings.temporal_address))
        except Exception:
            log.warning("Chưa nối được Temporal ở %s; sẽ thử lại", settings.temporal_address, exc_info=True)

    async def maintain(app: FastAPI) -> None:
        while True:
            await asyncio.sleep(RECONCILE_EVERY_SECONDS)
            if not isinstance(app.state.starter, TemporalStarter):
                await connect(app)
            if isinstance(app.state.starter, TemporalStarter):
                try:
                    await asyncio.to_thread(reconcile.run_once, app.state.session_factory, app.state.starter)
                except Exception:
                    log.warning("Bộ quét lỗi", exc_info=True)

    @asynccontextmanager
    async def hook(app: FastAPI):
        await connect(app)
        if isinstance(app.state.starter, TemporalStarter):
            await asyncio.to_thread(reconcile.run_once, app.state.session_factory, app.state.starter)
        task = asyncio.create_task(maintain(app))
        try:
            yield
        finally:
            task.cancel()

    return create_app(settings, _TemporalUnavailable(), lifespan_hook=hook)
