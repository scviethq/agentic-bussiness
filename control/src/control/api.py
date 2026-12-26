import re
import secrets
from contextlib import asynccontextmanager
from typing import Annotated

import blueprint
import sqlalchemy as sa
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from control import audit, catalog
from control.db import make_engine, make_session_factory
from control.models import Business, BusinessMember, Draft, Instance, User
from control.provisioning.starter import ProvisionStarter
from control.settings import Settings

SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}[a-z0-9]$")
RESERVED_SLUGS = {"www", "api", "admin", "studio", "control", "app"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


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
        return v

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        if not SLUG_RE.match(v):
            raise ValueError("Tên miền con chỉ gồm chữ thường không dấu, số và dấu gạch, dài 3–32 ký tự, "
                             "bắt đầu bằng chữ và không kết thúc bằng dấu gạch")
        if v in RESERVED_SLUGS:
            raise ValueError("Tên miền con này dành riêng cho hệ thống")
        return v

    @field_validator("admin_email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        if v is not None and not EMAIL_RE.match(v.strip()):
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


def create_app(settings: Settings, starter: ProvisionStarter) -> FastAPI:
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
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="Control plane", lifespan=lifespan)
    app.include_router(router)
    return app
