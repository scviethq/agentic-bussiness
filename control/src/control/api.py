import asyncio
import logging
import re
import secrets
import unicodedata
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

import blueprint
import sqlalchemy as sa
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from temporalio.client import Client

from control import audit, catalog
from control.db import make_engine, make_session_factory
from control.models import Business, BusinessMember, Deployment, Draft, Instance, Release, User
from control.provisioning import reconcile
from control.provisioning.starter import AlreadyRunning, ProvisionStarter, TemporalStarter
from control.settings import Settings

log = logging.getLogger(__name__)

SLUG_RE = re.compile(r"[a-z][a-z0-9-]{1,30}[a-z0-9]")
RESERVED_SLUGS = {"www", "api", "admin", "studio", "control", "app"}
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _has_bad_char(v: str) -> bool:
    """Ký tự điều khiển, xuống dòng hoặc ký tự hỏng: CSDL và file .env không giữ được."""
    return any(unicodedata.category(ch) in {"Cc", "Cs", "Zl", "Zp"} for ch in v)


class BusinessIn(BaseModel):
    name: str
    slug: str
    admin_email: str | None = None
    business_types: list[str] = Field(min_length=1)
    modules: list[str] = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not 1 <= len(v) <= 120:
            raise ValueError("Tên doanh nghiệp phải dài từ 1 đến 120 ký tự")
        if _has_bad_char(v):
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
        if v is not None and (not EMAIL_RE.fullmatch(v.strip()) or _has_bad_char(v.strip())):
            raise ValueError("Email quản trị không hợp lệ")
        return v.strip() if v else None

    @field_validator("business_types", "modules")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("Có mục bị chọn hai lần")
        return v


class InstanceOut(BaseModel):
    status: str
    status_reason: str | None
    url: str | None


class BusinessOut(BaseModel):
    slug: str
    name: str
    business_types: list[str]
    modules: list[str]
    release_version: int
    instance: InstanceOut


def business_out(session: Session, business: Business) -> BusinessOut:
    draft = session.get(Draft, business.id)
    inst = session.scalars(
        sa.select(Instance).where(Instance.business_id == business.id, Instance.environment == "live")
    ).one()
    return BusinessOut(
        slug=business.slug,
        name=business.name,
        business_types=draft.doc["business"]["business_types"],
        modules=[mi["type"] for mi in draft.doc["module_instances"].values()],
        release_version=business.release_version,
        instance=InstanceOut(status=inst.status, status_reason=inst.status_reason, url=inst.url),
    )


def get_session(request: Request):
    with request.app.state.session_factory() as s:
        yield s


SessionDep = Annotated[Session, Depends(get_session)]


def require_admin(request: Request, authorization: Annotated[str | None, Header()] = None) -> str:
    """Lát 0: một token quản trị, ứng với người dùng bootstrap_admin_email. Trả actor cho nhật ký."""
    settings: Settings = request.app.state.settings
    scheme, _, token = (authorization or "").partition(" ")
    if scheme != "Bearer" or not secrets.compare_digest(token.encode(), settings.control_admin_token.encode()):
        raise HTTPException(401, "Thiếu hoặc sai token quản trị", headers={"WWW-Authenticate": "Bearer"})
    return settings.bootstrap_admin_email


Actor = Annotated[str, Depends(require_admin)]


def ensure_bootstrap_admin(session: Session, email: str) -> User:
    user = session.scalars(sa.select(User).where(User.email == email)).one_or_none()
    if user is None:
        session.execute(sa.text('INSERT INTO identity."user" (email) VALUES (:e) ON CONFLICT (email) DO NOTHING'),
                        {"e": email})
        user = session.scalars(sa.select(User).where(User.email == email)).one()
    return user


def load_business(session: Session, slug: str) -> Business:
    business = session.scalars(sa.select(Business).where(Business.slug == slug)).one_or_none()
    if business is None:
        raise HTTPException(404, "Không có doanh nghiệp này")
    return business


router = APIRouter(prefix="/api", dependencies=[Depends(require_admin)])


@router.get("/catalog")
def get_catalog(session: SessionDep) -> dict:
    return {"business_types": catalog.business_types(session), "module_types": catalog.module_types(session)}


@router.post("/businesses", status_code=201)
def create_business(body: BusinessIn, session: SessionDep, actor: Actor, request: Request) -> BusinessOut:
    settings: Settings = request.app.state.settings
    known_types = {x["key"] for x in catalog.business_types(session)}
    prefixes = catalog.module_prefixes(session)
    if unknown := [t for t in body.business_types if t not in known_types]:
        raise HTTPException(422, f"Loại hình kinh doanh không có trong danh mục: {', '.join(unknown)}")
    if unknown := [m for m in body.modules if m not in prefixes]:
        raise HTTPException(422, f"Phân hệ không có trong danh mục: {', '.join(unknown)}")

    doc = catalog.initial_draft(body.name, body.business_types, body.modules, prefixes)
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
    session.add(Draft(business_id=business.id, doc=doc, schema_version=doc["schema_version"], revision=1, removed=[]))
    session.add(Instance(business_id=business.id, environment="live", status="draft", driver=settings.driver,
                         bundle_version=settings.bundle_version))
    user = ensure_bootstrap_admin(session, actor)
    session.add(BusinessMember(user_id=user.id, business_id=business.id, can_edit=True, can_publish=True,
                               can_operate=True))
    audit.record(session, actor, "business.created", business.id,
                 {"slug": body.slug, "name": body.name, "business_types": body.business_types,
                  "modules": body.modules})
    session.commit()
    return business_out(session, business)


@router.get("/businesses")
def list_businesses(session: SessionDep) -> list[BusinessOut]:
    return [business_out(session, b) for b in session.scalars(sa.select(Business).order_by(Business.created_at,
                                                                                            Business.slug))]


@router.get("/businesses/{slug}")
def get_business(slug: str, session: SessionDep) -> BusinessOut:
    return business_out(session, load_business(session, slug))


def lock_live_instance(session: Session, business: Business) -> Instance:
    return session.scalars(
        sa.select(Instance).where(Instance.business_id == business.id, Instance.environment == "live")
        .with_for_update()
    ).one()


def start_after_commit(request: Request, instance_id) -> None:
    """Gọi starter sau khi commit. Lỗi thì chỉ ghi log: bộ quét sẽ gọi lại."""
    try:
        request.app.state.starter.start_provision(str(instance_id))
    except AlreadyRunning:
        pass
    except Exception:
        log.warning("Không bắt đầu được cấp phát cho %s; bộ quét sẽ thử lại", instance_id, exc_info=True)


@router.post("/businesses/{slug}/publish", status_code=202)
def publish(slug: str, session: SessionDep, actor: Actor, request: Request) -> BusinessOut:
    business = load_business(session, slug)
    inst = lock_live_instance(session, business)
    if inst.status == "error":
        raise HTTPException(409, "Lần tạo trước bị lỗi, hãy bấm Thử lại")
    if inst.status != "draft":
        raise HTTPException(409, "Bản chạy đang được tạo hoặc đã chạy")
    draft = session.get(Draft, business.id)
    if problems := blueprint.validate(draft.doc):
        raise HTTPException(422, {"message": "Bản nháp không hợp lệ", "problems": [p.to_dict() for p in problems]})

    business.release_version += 1
    release = Release(business_id=business.id, version=business.release_version, doc=draft.doc,
                      schema_version=draft.schema_version, content_hash=blueprint.content_hash(draft.doc),
                      draft_revision=draft.revision, template_key=draft.template_key,
                      template_version=draft.template_version, created_by=actor)
    session.add(release)
    session.flush()
    last_seq = session.scalar(sa.select(sa.func.max(Deployment.seq)).where(Deployment.instance_id == inst.id)) or 0
    now = datetime.now(UTC)
    payload = {"seq": last_seq + 1, "version": release.version, "instance_id": str(inst.id),
               "issued_at": now.isoformat(), "slug": business.slug, "blueprint": draft.doc}
    session.add(Deployment(instance_id=inst.id, release_id=release.id, seq=last_seq + 1, payload=payload,
                           created_at=now))
    inst.status, inst.status_reason = "provisioning", None
    audit.record(session, actor, "business.published", business.id,
                 {"version": release.version, "seq": last_seq + 1, "content_hash": release.content_hash})
    session.commit()
    start_after_commit(request, inst.id)
    return business_out(session, business)


@router.post("/businesses/{slug}/retry", status_code=202)
def retry(slug: str, session: SessionDep, actor: Actor, request: Request) -> BusinessOut:
    business = load_business(session, slug)
    inst = lock_live_instance(session, business)
    if inst.status != "error":
        raise HTTPException(409, "Chỉ thử lại được khi bản chạy đang lỗi")
    previous = inst.status_reason
    inst.status, inst.status_reason = "provisioning", None
    audit.record(session, actor, "instance.retried", business.id,
                 {"instance_id": str(inst.id), "previous_reason": previous})
    session.commit()
    start_after_commit(request, inst.id)
    return business_out(session, business)


def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Như mặc định của FastAPI nhưng không trả lại giá trị đã gửi: nó có thể chứa ký tự không mã hóa được."""
    return JSONResponse({"detail": [{k: e[k] for k in ("type", "loc", "msg")} for e in exc.errors()]}, 422)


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
        with app.state.session_factory() as s:
            ensure_bootstrap_admin(s, settings.bootstrap_admin_email)
            s.commit()
        try:
            if lifespan_hook is None:
                yield
            else:
                async with lifespan_hook(app):
                    yield
        finally:
            engine.dispose()

    app = FastAPI(title="Control plane", lifespan=lifespan)
    app.add_exception_handler(RequestValidationError, invalid_input)
    app.include_router(router)
    return app


RECONCILE_EVERY_SECONDS = 60


class _TemporalUnavailable:
    def start_provision(self, instance_id: str) -> None:
        raise ConnectionError("Chưa kết nối được Temporal")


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
