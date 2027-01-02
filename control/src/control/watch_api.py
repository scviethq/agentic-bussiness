"""Trang Vận hành: doanh nghiệp nào đang có chuyện gì. Và đổi khóa mã hóa của một bản chạy."""
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from control import audit
from control.api_common import CurrentUser, SessionDep, live_instance, load_business, require_user
from control.config_api import ask, not_ready
from control.models import Business, BusinessMember, Instance, Watch
from control.watch import Problem, said

BEFORE = "0.19.0"  # tới phiên bản này thì bản chạy chưa tự xét mình và chưa đổi được khóa
LATE = timedelta(minutes=15)

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])


class ProblemOut(BaseModel):
    code: str
    text: str
    todo: str
    since: datetime | None


class WatchOut(BaseModel):
    slug: str
    name: str
    status: str
    operation: str | None
    bundle_version: str
    asked_at: datetime | None
    partial: bool
    late: bool  # đáng lẽ phải được hỏi thăm rồi mà chưa: worker của Studio dừng
    problems: list[ProblemOut]


def _row(b: Business, inst: Instance, w: Watch | None, now: datetime) -> WatchOut:
    found = []
    if inst.status == "error":
        found.append(ProblemOut(code="failed", text=f"Thao tác vừa rồi bị hỏng. {inst.status_reason or ''}".strip(), since=inst.updated_at,
                                todo="Mở trang doanh nghiệp, đọc lý do rồi bấm Thử lại."))
    for p in map(Problem.model_validate, w.problems if w else []):
        text, todo = said(p)
        found.append(ProblemOut(code=p.code, text=text, todo=todo, since=p.since))
    watched = inst.status == "running" and inst.operation is None
    return WatchOut(slug=b.slug, name=b.name, status=inst.status, operation=inst.operation, bundle_version=inst.bundle_version, asked_at=w and w.asked_at,
                    partial=bool(w and w.partial), late=watched and now - max(inst.updated_at, w.asked_at if w else inst.updated_at) > LATE, problems=found)


@router.get("/watch")
def get_watch(session: SessionDep, user: CurrentUser) -> list[WatchOut]:
    mine = (sa.select(Business, Instance, Watch).join(Instance, Instance.business_id == Business.id).outerjoin(Watch, Watch.instance_id == Instance.id)
            .where(Instance.environment == "live").order_by(Business.created_at, Business.slug))
    if not user.is_admin:
        mine = mine.where(Business.id.in_(sa.select(BusinessMember.business_id).where(BusinessMember.user_id == user.id)))
    now = datetime.now(UTC)
    return [_row(*row, now) for row in session.execute(mine)]


class Rotated(BaseModel):
    resealed: int  # số bí mật đã mã hóa lại


@router.post("/businesses/{slug}/key")
def rotate_key(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> Rotated:
    business = load_business(session, slug, user, "operate")
    inst = live_instance(session, business)
    if reason := not_ready(session, inst, BEFORE):
        raise HTTPException(409, reason)
    business_id = business.id
    done = Rotated.model_validate(ask(request, session, inst, "key.rotate", {"by": user.email}))
    audit.record(session, user.email, "instance.key_rotated", business_id, done.model_dump())
    session.commit()
    return done
