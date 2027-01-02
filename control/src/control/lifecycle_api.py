"""Các thao tác trên một bản chạy đã có. Mỗi đường vào chỉ nhận việc rồi trả 202; workflow làm phần còn lại."""
import logging
import re
import unicodedata
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, field_validator

from control import audit
from control.api_common import (
    Admin,
    BusinessOut,
    CurrentUser,
    SessionDep,
    business_out,
    live_instance,
    load_business,
    purge_after,
    require_admin,
    require_user,
    start_after_commit,
)
from control.models import Business, Deployment, Instance, User
from control.operations import begin_operation, lock_idle
from control.provisioning.starter import AlreadyRunning, BackupsUnavailable
from deploy_driver.versions import is_newer

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])


def _begin(slug: str, operation: str, session: SessionDep, user: User, request: Request, *, allowed: set[str],
           args: dict | None = None, check: Callable[[Instance], None] = lambda inst: None) -> BusinessOut:
    """check chạy sau khi đã giữ được bản chạy; nó raise HTTPException thì mọi thứ được trả lại như cũ."""
    business = load_business(session, slug, user, "operate")
    inst = live_instance(session, business)
    begin_operation(session, inst, operation, allowed=allowed, args=args)
    check(inst)
    audit.record(session, user.email, f"instance.{operation}_requested", business.id,
                 {"instance_id": str(inst.id), **(args or {})})
    session.commit()
    start_after_commit(request, inst)
    return business_out(session, business, request.app.state.settings, user)


@router.post("/businesses/{slug}/pause", status_code=202)
def pause(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> BusinessOut:
    return _begin(slug, "pause", session, user, request, allowed={"running"})


@router.post("/businesses/{slug}/resume", status_code=202)
def resume(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> BusinessOut:
    return _begin(slug, "resume", session, user, request, allowed={"paused"})


@router.post("/businesses/{slug}/upgrade", status_code=202)
def upgrade(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> BusinessOut:
    target = request.app.state.settings.bundle_version

    def check(inst: Instance) -> None:
        if inst.bundle_version == target:
            raise HTTPException(409, "Đang ở bản mới nhất")
        if not is_newer(target, inst.bundle_version):
            raise HTTPException(409, f"Bản đang chạy {inst.bundle_version} mới hơn bản của trung tâm {target}")

    return _begin(slug, "upgrade", session, user, request, allowed={"running"}, args={"target": target}, check=check)


@router.post("/upgrades", status_code=202)
def upgrade_all(session: SessionDep, user: Admin, request: Request) -> dict:
    """Nâng mọi bản đang chạy và đang rảnh, lần lượt; bản đầu danh sách là bản thử trước."""
    target = request.app.state.settings.bundle_version
    ready = session.execute(
        sa.select(Business.slug, Instance.bundle_version).join(Instance).where(
            Instance.environment == "live", Instance.status == "running", Instance.operation.is_(None),
        ).order_by(Business.created_at, Business.slug))
    slugs = [slug for slug, version in ready if is_newer(target, version)]
    if not slugs:
        raise HTTPException(409, "Không có bản chạy nào cần nâng cấp")
    audit.record(session, user.email, "fleet.requested", None, {"target": target, "slugs": slugs})
    try:
        request.app.state.starter.start_fleet(slugs, target)
    except AlreadyRunning as e:
        raise HTTPException(409, "Đang có một đợt nâng cấp chạy dở") from e
    except Exception as e:
        log.warning("Không bắt đầu được đợt nâng cấp", exc_info=True)
        raise HTTPException(503, "Chưa bắt đầu được đợt nâng cấp, hãy thử lại sau ít phút") from e
    session.commit()
    return {"target": target, "slugs": slugs}


VIETNAM = timezone(timedelta(hours=7))


class ConfirmIn(BaseModel):
    confirm_name: str


BACKUP_NAME = re.compile(r"(\d{8}T\d{6}Z)(?:-([a-z]+(?:-[a-z]+)*))?\.sql\.gz")


class RestoreIn(ConfirmIn):
    backup: str

    @field_validator("backup")
    @classmethod
    def _backup(cls, v: str) -> str:
        if not BACKUP_NAME.fullmatch(v):
            raise ValueError("Tên bản sao lưu không hợp lệ")
        return v


class BackupOut(BaseModel):
    name: str
    size: int
    taken_at: datetime
    label: str | None


def same_name(a: str, b: str) -> bool:
    """Máy Mac có thể gửi chữ có dấu ở dạng tách rời (NFD): đưa về cùng một dạng rồi mới so."""
    return unicodedata.normalize("NFC", a).strip() == unicodedata.normalize("NFC", b).strip()


def require_same_name(session: SessionDep, slug: str, user: User, typed: str) -> None:
    if not same_name(typed, load_business(session, slug, user, "operate").name):
        raise HTTPException(422, "Tên gõ lại không khớp")


def _finish_now(slug: str, session: SessionDep, user: User, request: Request, inst: Instance, status: str,
                action: str) -> BusinessOut:
    """Bản nháp chưa có gì trên server: đổi trạng thái là xong, không cần workflow."""
    business = load_business(session, slug, user, "operate")
    inst.status, inst.status_reason = status, None
    inst.removed_at, inst.purged_at = datetime.now(UTC) if status == "removed" else None, None
    audit.record(session, user.email, action, business.id, {"instance_id": str(inst.id)})
    session.commit()
    return business_out(session, business, request.app.state.settings, user)


def _never_published(session: SessionDep, inst: Instance) -> bool:
    return not session.scalar(sa.select(sa.exists().where(Deployment.instance_id == inst.id)))


@router.post("/businesses/{slug}/remove", status_code=202)
def remove(slug: str, body: ConfirmIn, session: SessionDep, user: CurrentUser, request: Request) -> BusinessOut:
    require_same_name(session, slug, user, body.confirm_name)
    inst = live_instance(session, load_business(session, slug, user, "operate"))
    lock_idle(session, inst)
    if inst.status == "draft":
        return _finish_now(slug, session, user, request, inst, "removed", "instance.removed")
    return _begin(slug, "remove", session, user, request, allowed={"running", "paused", "error"})


@router.post("/businesses/{slug}/rebuild", status_code=202)
def rebuild(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> BusinessOut:
    inst = live_instance(session, load_business(session, slug, user, "operate"))
    lock_idle(session, inst)
    if inst.status == "removed" and _never_published(session, inst):
        return _finish_now(slug, session, user, request, inst, "draft", "instance.rebuilt")

    def check(inst: Instance) -> None:
        if inst.purged_at is not None:  # không còn dữ liệu cũ để phải giữ phiên bản cũ
            inst.bundle_version = request.app.state.settings.bundle_version
            # Lần gửi trước thuộc về dữ liệu đã xóa; để lại thì "Thử lại" tưởng còn dữ liệu và giữ mãi phiên bản này.
            session.execute(sa.update(Deployment).where(Deployment.instance_id == inst.id).values(result=None))
        inst.removed_at = inst.purged_at = None

    return _begin(slug, "provision", session, user, request, allowed={"removed"}, check=check)


@router.post("/businesses/{slug}/purge", status_code=202)
def purge(slug: str, body: ConfirmIn, session: SessionDep, user: CurrentUser, request: Request) -> BusinessOut:
    load_business(session, slug, user)  # người không tham gia nhận 404 trước, không biết doanh nghiệp có tồn tại
    require_admin(user)
    require_same_name(session, slug, user, body.confirm_name)

    def check(inst: Instance) -> None:
        if inst.purged_at is not None:
            raise HTTPException(409, "Dữ liệu đã được xóa hẳn rồi")
        due = purge_after(inst, request.app.state.settings)
        if datetime.now(UTC) < due:
            raise HTTPException(409, f"Dữ liệu được giữ tới {due.astimezone(VIETNAM):%H:%M ngày %d/%m/%Y}, "
                                     "sau đó mới xóa hẳn được")

    return _begin(slug, "purge", session, user, request, allowed={"removed"}, check=check)


@router.get("/businesses/{slug}/backups")
def list_backups(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> list[BackupOut]:
    inst = live_instance(session, load_business(session, slug, user, "operate"))
    if inst.status not in {"running", "error"}:
        raise HTTPException(503, "Bản chạy đang không chạy nên chưa đọc được danh sách sao lưu")
    instance_id = str(inst.id)
    session.close()  # đừng giữ kết nối CSDL trong lúc chờ worker
    try:
        found = request.app.state.starter.list_backups(instance_id)
    except (BackupsUnavailable, ConnectionError) as e:
        raise HTTPException(503, f"Chưa đọc được danh sách sao lưu. {e}") from e
    out = []
    for b in found:
        if m := BACKUP_NAME.fullmatch(b["name"]):
            taken_at = datetime.strptime(m[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
            out.append(BackupOut(name=b["name"], size=b["size"], taken_at=taken_at, label=m[2]))
    return out


@router.post("/businesses/{slug}/restore", status_code=202)
def restore(slug: str, body: RestoreIn, session: SessionDep, user: CurrentUser, request: Request) -> BusinessOut:
    require_same_name(session, slug, user, body.confirm_name)
    return _begin(slug, "restore", session, user, request, allowed={"running", "error"}, args={"backup": body.backup})
