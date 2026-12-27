"""Các thao tác trên một bản chạy đã có. Mỗi đường vào chỉ nhận việc rồi trả 202; workflow làm phần còn lại."""
import logging

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Request

from control import audit
from control.api_common import (
    Actor,
    BusinessOut,
    SessionDep,
    business_out,
    live_instance,
    load_business,
    require_admin,
    start_after_commit,
)
from control.models import Business, Instance
from control.operations import begin_operation
from control.provisioning.starter import AlreadyRunning

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api", dependencies=[Depends(require_admin)])


def _begin(slug: str, operation: str, session: SessionDep, actor: str, request: Request, *, allowed: set[str],
           args: dict | None = None) -> BusinessOut:
    business = load_business(session, slug)
    inst = live_instance(session, business)
    begin_operation(session, inst, operation, allowed=allowed, args=args)
    audit.record(session, actor, f"instance.{operation}_requested", business.id,
                 {"instance_id": str(inst.id), **(args or {})})
    session.commit()
    start_after_commit(request, inst)
    return business_out(session, business, request.app.state.settings)


@router.post("/businesses/{slug}/pause", status_code=202)
def pause(slug: str, session: SessionDep, actor: Actor, request: Request) -> BusinessOut:
    return _begin(slug, "pause", session, actor, request, allowed={"running"})


@router.post("/businesses/{slug}/resume", status_code=202)
def resume(slug: str, session: SessionDep, actor: Actor, request: Request) -> BusinessOut:
    return _begin(slug, "resume", session, actor, request, allowed={"paused"})


@router.post("/businesses/{slug}/upgrade", status_code=202)
def upgrade(slug: str, session: SessionDep, actor: Actor, request: Request) -> BusinessOut:
    target = request.app.state.settings.bundle_version
    inst = live_instance(session, load_business(session, slug))
    if inst.status == "running" and inst.operation is None and inst.bundle_version == target:
        raise HTTPException(409, "Đang ở bản mới nhất")
    return _begin(slug, "upgrade", session, actor, request, allowed={"running"}, args={"target": target})


@router.post("/upgrades", status_code=202)
def upgrade_all(session: SessionDep, actor: Actor, request: Request) -> dict:
    """Nâng mọi bản đang chạy và đang rảnh, lần lượt; bản đầu danh sách là bản thử trước."""
    target = request.app.state.settings.bundle_version
    slugs = list(session.scalars(
        sa.select(Business.slug).join(Instance).where(
            Instance.environment == "live", Instance.status == "running", Instance.operation.is_(None),
            Instance.bundle_version != target,
        ).order_by(Business.created_at, Business.slug)))
    if not slugs:
        raise HTTPException(409, "Không có bản chạy nào cần nâng cấp")
    audit.record(session, actor, "fleet.requested", None, {"target": target, "slugs": slugs})
    try:
        request.app.state.starter.start_fleet(slugs, target)
    except AlreadyRunning as e:
        raise HTTPException(409, "Đang có một đợt nâng cấp chạy dở") from e
    except Exception as e:
        log.warning("Không bắt đầu được đợt nâng cấp", exc_info=True)
        raise HTTPException(503, "Chưa bắt đầu được đợt nâng cấp, hãy thử lại sau ít phút") from e
    session.commit()
    return {"target": target, "slugs": slugs}
