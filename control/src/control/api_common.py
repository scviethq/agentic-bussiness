"""Phần dùng chung của các đường vào API: xác thực, nạp business, dạng trả về, bắt đầu thao tác."""
import logging
import time
import unicodedata
from datetime import datetime, timedelta
from typing import Annotated, Literal

import sqlalchemy as sa
from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from control import accounts
from control.models import Business, BusinessMember, Deployment, Draft, Instance, Release, Server, User
from control.drivers.site import connected
from control.provisioning.starter import AlreadyRunning
from control.settings import Settings
from deploy_driver.versions import is_newer

log = logging.getLogger(__name__)


class Agent(BaseModel):
    """Trạm tự kể về mình ở mỗi lần hỏi việc."""
    version: str = Field("", max_length=60)
    disk_free_gb: float | None = None
    disk_total_gb: float | None = None
    memory_free_gb: float | None = None
    memory_total_gb: float | None = None
    last_export_at: datetime | None = None
    export_problem: str | None = Field(None, max_length=300)


class SiteOut(BaseModel):
    address: str
    joined: bool
    connected: bool
    seen_at: datetime | None
    agent: Agent


def site_out(server: Server) -> SiteOut | None:
    if server.driver != "site":
        return None
    return SiteOut(address=server.address, joined=server.token_hash is not None, connected=connected(server),
                   seen_at=server.seen_at, agent=Agent.model_validate(server.agent))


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
    site: SiteOut | None  # server của khách


class BusinessOut(BaseModel):
    slug: str
    name: str
    business_types: list[str]
    modules: list[str]
    release_version: int  # bản mới nhất đã phát hành
    running_version: int | None  # bản mà bản chạy đã nhận gần nhất
    can_purge: bool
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


def has_run(session: Session, inst: Instance) -> bool:
    """Bản chạy đã từng nhận một bản phát hành."""
    return session.scalar(sa.select(sa.exists().where(Deployment.instance_id == inst.id,
                                                      Deployment.result.startswith("accepted"))))


def running_release(session: Session, inst: Instance) -> Release | None:
    """Bản phát hành mà bản chạy đã nhận gần nhất."""
    return session.scalars(
        sa.select(Release).join(Deployment, Deployment.release_id == Release.id)
        .where(Deployment.instance_id == inst.id, Deployment.result.startswith("accepted"))
        .order_by(Deployment.seq.desc()).limit(1)
    ).one_or_none()


def unanswered(session: Session, inst: Instance) -> int | None:
    """Số bản của lần gửi mới nhất chưa bị từ chối, nếu lần đó không có câu trả lời."""
    last = session.execute(
        sa.select(Release.version, Deployment.result).join(Release, Deployment.release_id == Release.id)
        .where(Deployment.instance_id == inst.id, ~sa.func.coalesce(Deployment.result, "").startswith("rejected"))
        .order_by(Deployment.seq.desc()).limit(1)).one_or_none()
    return last.version if last and last.result is None else None


def business_out(session: Session, business: Business, settings: Settings, user: User) -> BusinessOut:
    draft = session.get(Draft, business.id)
    inst = live_instance(session, business)
    running = running_release(session, inst)
    return BusinessOut(
        slug=business.slug,
        name=business.name,
        business_types=draft.doc["business"]["business_types"],
        modules=[mi["type"] for mi in draft.doc["module_instances"].values()],
        release_version=business.release_version,
        running_version=running and running.version,
        can_purge=user.is_admin,
        instance=InstanceOut(
            status=inst.status, status_reason=inst.status_reason, url=inst.url, operation=inst.operation,
            server=inst.server_key, bundle_version=inst.bundle_version, latest_version=settings.bundle_version,
            upgrade_available=is_newer(settings.bundle_version, inst.bundle_version),
            removed_at=inst.removed_at, purge_after=purge_after(inst, settings), purged_at=inst.purged_at,
            site=site_out(session.get(Server, inst.server_key)),
        ),
    )


def has_bad_char(v: str) -> bool:
    """Ký tự điều khiển, xuống dòng hoặc ký tự hỏng: CSDL và file .env không giữ được."""
    return any(unicodedata.category(ch) in {"Cc", "Cs", "Zl", "Zp"} for ch in v)


def get_session(request: Request):
    with request.app.state.session_factory() as s:
        yield s


SessionDep = Annotated[Session, Depends(get_session)]


def check_origin(request: Request) -> None:
    """Lệnh phải đến từ trang Studio. Trang của các doanh nghiệp cùng tên miền gốc, nên SameSite không chặn được chúng."""
    if request.method not in {"GET", "HEAD", "OPTIONS"} and \
            request.headers.get("origin") != request.app.state.settings.studio_origin:
        raise HTTPException(403, "Lệnh không đến từ trang Studio")


def cookie_name(request: Request) -> str:
    """Tiền tố __Host- khiến trình duyệt không cho tên miền con nào khác đặt đè; nó đòi https nên máy lập trình bỏ đi."""
    return "__Host-studio" if request.app.state.settings.studio_origin.startswith("https://") else "studio"


def require_user(request: Request, _: Annotated[None, Depends(check_origin)]) -> User:
    """Dùng transaction riêng: phần sau được giữ kết nối và rollback tùy ý mà không ảnh hưởng tới phiên."""
    token = request.cookies.get(cookie_name(request))
    if token:
        with request.app.state.session_factory.begin() as s:
            if user := accounts.session_user(s, token):
                return user
    raise HTTPException(401, "Hãy đăng nhập")


CurrentUser = Annotated[User, Depends(require_user)]


def half_user(request: Request, _: Annotated[None, Depends(check_origin)]) -> User:
    """Đã đúng mật khẩu, có thể còn thiếu bước hai."""
    token = request.cookies.get(cookie_name(request))
    if token:
        with request.app.state.session_factory.begin() as s:
            if user := accounts.session_user(s, token, half=True):
                return user
    raise HTTPException(401, "Hãy đăng nhập")


HalfUser = Annotated[User, Depends(half_user)]


def require_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(403, "Việc này cần quyền quản trị")
    return user


Admin = Annotated[User, Depends(require_admin)]


def load_business(session: Session, slug: str, user: User,
                  right: Literal["edit", "publish", "operate"] | None = None) -> Business:
    """Người không tham gia nhận đúng câu trả lời như khi doanh nghiệp không tồn tại."""
    found = session.execute(
        sa.select(Business, BusinessMember).outerjoin(
            BusinessMember, sa.and_(BusinessMember.business_id == Business.id, BusinessMember.user_id == user.id))
        .where(Business.slug == slug)).one_or_none()
    if found is None or (found.BusinessMember is None and not user.is_admin):
        raise HTTPException(404, "Không có doanh nghiệp này")
    if right and not user.is_admin and not getattr(found.BusinessMember, f"can_{right}"):
        raise HTTPException(403, "Bạn chưa được giao việc này ở doanh nghiệp này")
    return found.Business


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
