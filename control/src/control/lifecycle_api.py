"""Các thao tác trên một bản chạy đã có. Mỗi đường vào chỉ nhận việc rồi trả 202; workflow làm phần còn lại."""
from fastapi import APIRouter, Depends, Request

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
from control.operations import begin_operation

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
