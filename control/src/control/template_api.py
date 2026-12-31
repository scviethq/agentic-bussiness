"""Mẫu ngành: chọn mẫu, xem doanh nghiệp khác mẫu ở đâu, lấy lại theo mẫu, lên bản mẫu mới."""
from collections.abc import Callable
from dataclasses import asdict
from typing import Literal

import blueprint
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from control import audit, templates
from control.api_common import CurrentUser, SessionDep, load_business, require_user
from control.design_api import ChangeOut, FollowedOut, RevisionIn, _refuse, followed, keep_locks
from control.models import Business, Draft, User
from control.templates import ABSENT, Template

listing = APIRouter(prefix="/api", dependencies=[Depends(require_user)])
router = APIRouter(prefix="/api/businesses/{slug}/template", dependencies=[Depends(require_user)])


class TemplateOut(BaseModel):
    key: str
    version: int
    name: str
    description: str
    origin: str
    todo: list[str]


def link(template: Template | None) -> dict[str, str]:
    return {"template_key": template.key, "template_version": str(template.version)} if template else {}


def template_out(t: Template) -> TemplateOut:
    return TemplateOut(key=t.key, version=t.version, name=t.name, description=t.description, origin=t.origin, todo=list(t.todo))


@listing.get("/templates")
def list_templates() -> list[TemplateOut]:
    return [template_out(t) for t in templates.latest()]


class PartOut(BaseModel):
    section: str
    key: str
    name: str
    state: Literal["same", "changed", "added", "removed"]
    locked: bool
    change: ChangeOut | None


class StepOut(BaseModel):
    section: str
    key: str
    name: str
    kind: Literal["take", "ask", "lock"]
    theirs: ChangeOut | None  # mẫu đổi gì
    mine: ChangeOut | None  # doanh nghiệp đã đổi gì
    both: bool  # gộp được cả hai


class UpdateOut(BaseModel):
    version: int
    notes: list[str]
    steps: list[StepOut]


class ComparisonOut(BaseModel):
    revision: int
    following: FollowedOut | None
    todo: list[str]
    parts: list[PartOut]
    update: UpdateOut | None


def change_out(change: templates.Change | None) -> ChangeOut | None:
    return ChangeOut(**asdict(change)) if change else None


def notes_between(old: Template, new: Template) -> list[str]:
    """Ghi chú của mọi bản nằm giữa, vì có thể lên một lần qua vài bản."""
    between = [templates.find(new.key, v) for v in range(old.version + 1, new.version + 1)]
    return [note for t in between if t for note in t.notes]


def comparison(draft: Draft) -> ComparisonOut:
    template = templates.find(draft.template_key, draft.template_version)
    if template is None:
        return ComparisonOut(revision=draft.revision, following=None, todo=[], parts=[], update=None)
    newest = templates.find(template.key)
    update = None
    if newest.version > template.version:
        steps = templates.plan(draft.doc, template, newest)
        update = UpdateOut(version=newest.version, notes=notes_between(template, newest),
                           steps=[StepOut(section=s.part[0], key=s.part[1], name=s.name, kind=s.kind, theirs=change_out(s.theirs), mine=change_out(s.mine),
                                          both=s.both is not ABSENT) for s in steps])
    return ComparisonOut(
        revision=draft.revision, following=followed(draft), todo=list(template.todo), update=update,
        parts=[PartOut(section=d.part[0], key=d.part[1], name=d.name, state=d.state, locked=d.locked, change=change_out(d.change))
               for d in templates.compare(template, draft.doc)])


@router.get("")
def get_comparison(slug: str, session: SessionDep, user: CurrentUser) -> ComparisonOut:
    return comparison(session.get(Draft, load_business(session, slug, user).id))


def change_draft(session: Session, business: Business, user: User, revision: int, action: str, work: Callable[[Draft], tuple[dict, dict]]) -> ComparisonOut:
    """`work` nhận bản nháp đã khóa, có thể đổi mẫu đang theo, trả nội dung mới và điều cần ghi nhật ký."""
    draft = session.get(Draft, business.id, with_for_update=True, populate_existing=True)
    if draft.revision != revision:
        raise HTTPException(409, "Bản nháp vừa có người sửa. Hãy xem lại rồi bấm lần nữa")
    doc, said = work(draft)
    if problems := blueprint.validate(doc):
        raise _refuse("Chưa lưu được, kết quả không đúng dạng bản thiết kế", problems)
    keep_locks(draft, doc)
    draft.doc, draft.schema_version, draft.revision = doc, doc["schema_version"], revision + 1
    audit.record(session, user.email, action, business.id, {"revision": draft.revision, "content_hash": blueprint.content_hash(doc), **said})
    out = comparison(draft)
    session.commit()
    return out


class FollowIn(RevisionIn):
    key: str | None = Field(None, max_length=60)  # trống: thôi theo mẫu, nội dung giữ nguyên
    replace: bool = False  # thay cả bản nháp bằng mẫu; không thì chỉ gắn vào để so


@router.put("")
def follow(slug: str, body: FollowIn, session: SessionDep, user: CurrentUser) -> ComparisonOut:
    business = load_business(session, slug, user, "edit")
    template = templates.find(body.key)
    if body.key is not None and template is None:
        raise HTTPException(422, "Không có mẫu ngành này")

    def work(draft: Draft) -> tuple[dict, dict]:
        was = link(templates.find(draft.template_key, draft.template_version))
        draft.template_key = template and template.key
        draft.template_version = template and str(template.version)
        return (template.fill(business.name) if template and body.replace else draft.doc,
                {**link(template), "from": was, "replaced": bool(template and body.replace)})

    return change_draft(session, business, user, body.revision, "template.followed" if template else "template.left", work)


class PartIn(BaseModel):
    section: str = Field(max_length=40)
    key: str = Field(max_length=200)


class ResetIn(RevisionIn):
    parts: list[PartIn] = Field(min_length=1, max_length=500)


def followed_template(draft: Draft) -> Template:
    template = templates.find(draft.template_key, draft.template_version)
    if template is None:
        raise HTTPException(409, "Doanh nghiệp này không theo mẫu ngành nào")
    return template


@router.post("/reset")
def reset(slug: str, body: ResetIn, session: SessionDep, user: CurrentUser) -> ComparisonOut:
    """Lấy lại nội dung của mẫu cho vài phần tử đã sửa hoặc đã bỏ."""
    business = load_business(session, slug, user, "edit")

    def work(draft: Draft) -> tuple[dict, dict]:
        theirs = templates.parts(followed_template(draft).fill(business.name))
        wanted = {(p.section, p.key): theirs.get((p.section, p.key), ABSENT) for p in body.parts}
        if ABSENT in wanted.values():
            raise HTTPException(422, "Có phần không nằm trong mẫu, nên không có gì để lấy lại")
        return templates.rebuild(draft.doc, wanted), {"items": [f"{s}/{k}" for s, k in wanted]}

    return change_draft(session, business, user, body.revision, "template.reset", work)


class ChoiceIn(PartIn):
    choice: Literal["mine", "theirs", "both"]


class UpgradeIn(RevisionIn):
    version: int  # bản mẫu người bấm đang xem
    choices: list[ChoiceIn] = Field(default=[], max_length=500)


@router.post("/upgrade")
def upgrade(slug: str, body: UpgradeIn, session: SessionDep, user: CurrentUser) -> ComparisonOut:
    business = load_business(session, slug, user, "edit")

    def work(draft: Draft) -> tuple[dict, dict]:
        old = followed_template(draft)
        new = templates.find(old.key)
        if new.version != body.version or new.version <= old.version:
            raise HTTPException(409, "Mẫu vừa đổi bản. Hãy tải lại trang rồi xem lại")
        doc, waiting = templates.upgraded(draft.doc, old, new, {(c.section, c.key): c.choice for c in body.choices})
        if waiting:
            raise _refuse(f"Còn {len(waiting)} chỗ chưa chọn: {', '.join(s.name for s in waiting[:10])}")
        draft.template_version = str(new.version)
        return doc, {"template_key": new.key, "from_version": old.version, "to_version": new.version,
                     "choices": {f"{c.section}/{c.key}": c.choice for c in body.choices}}

    return change_draft(session, business, user, body.revision, "template.upgraded", work)
