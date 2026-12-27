"""Phần dùng chung của các đường vào API: xác thực, nạp business, dạng trả về, bắt đầu thao tác."""
import logging
import secrets
import time
from datetime import datetime, timedelta
from typing import Annotated

import sqlalchemy as sa
from fastapi import Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from control.models import Business, Draft, Instance
from control.operations import is_newer
from control.provisioning.starter import AlreadyRunning
from control.settings import Settings

log = logging.getLogger(__name__)


class InstanceOut(BaseModel):
    status: str
    status_reason: str | None
    url: str | None
    operation: str | None
    server: str
    bundle_version: str
    latest_version: str
    upgrade_available: bool
    removed_at: datetime | None
    purge_after: datetime | None
    purged_at: datetime | None


class BusinessOut(BaseModel):
    slug: str
    name: str
    business_types: list[str]
    modules: list[str]
    release_version: int
    instance: InstanceOut


def purge_after(inst: Instance, settings: Settings) -> datetime | None:
    """Từ lúc này mới được xóa hẳn. None: chưa gỡ, hoặc đã xóa rồi."""
    if inst.removed_at is None or inst.purged_at is not None:
        return None
    return inst.removed_at + timedelta(days=settings.keep_removed_days)


def live_instance(session: Session, business: Business) -> Instance:
    return session.scalars(
        sa.select(Instance).where(Instance.business_id == business.id, Instance.environment == "live")
    ).one()


def business_out(session: Session, business: Business, settings: Settings) -> BusinessOut:
    draft = session.get(Draft, business.id)
    inst = live_instance(session, business)
    return BusinessOut(
        slug=business.slug,
        name=business.name,
        business_types=draft.doc["business"]["business_types"],
        modules=[mi["type"] for mi in draft.doc["module_instances"].values()],
        release_version=business.release_version,
        instance=InstanceOut(
            status=inst.status, status_reason=inst.status_reason, url=inst.url, operation=inst.operation,
            server=inst.server_key, bundle_version=inst.bundle_version, latest_version=settings.bundle_version,
            upgrade_available=is_newer(settings.bundle_version, inst.bundle_version),
            removed_at=inst.removed_at, purge_after=purge_after(inst, settings), purged_at=inst.purged_at,
        ),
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


def load_business(session: Session, slug: str) -> Business:
    business = session.scalars(sa.select(Business).where(Business.slug == slug)).one_or_none()
    if business is None:
        raise HTTPException(404, "Không có doanh nghiệp này")
    return business


def start_after_commit(request: Request, inst: Instance) -> None:
    """Gọi starter sau khi commit. Lỗi thì chỉ ghi log: bộ quét sẽ gọi lại."""
    for wait in (0.1, 0.3, 0.6, 1.0, None):
        try:
            request.app.state.starter.start(str(inst.id), inst.operation)
            return
        except AlreadyRunning:
            # Bản chạy vừa được nhả mà workflow trước chưa đóng hẳn, thường chỉ vài chục mili giây.
            if wait is None:
                log.warning("Workflow trước của %s chưa đóng; bộ quét sẽ gọi lại", inst.id)
                return
            time.sleep(wait)
        except Exception:
            log.warning("Không bắt đầu được %s cho %s; bộ quét sẽ thử lại", inst.operation, inst.id, exc_info=True)
            return
