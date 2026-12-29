"""Bản thiết kế của một doanh nghiệp: nạp, tải xuống, kiểm, so với bản đang chạy."""
import json
from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Literal

import blueprint
import sqlalchemy as sa
from core.catalog import load_catalog
from core.changes import changes
from core.checks import check
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from control import audit
from control.api_common import CurrentUser, SessionDep, live_instance, load_business, require_user, running_release
from control.models import Business, Draft, Release, User

MAX_BYTES = 1_000_000  # nginx của Studio cũng chặn ở 1 MB


def check_size(request: Request) -> None:
    size = request.headers.get("content-length", "")
    if size.isascii() and size.isdigit() and int(size) > MAX_BYTES:
        raise HTTPException(413, "File lớn hơn 1 MB")


router = APIRouter(prefix="/api/businesses/{slug}", dependencies=[Depends(require_user)])


class FindingOut(BaseModel):
    code: str
    message: str
    blocking: bool


class ChangeOut(BaseModel):
    section: str
    name: str
    kind: Literal["added", "changed", "removed"]


class ReleaseOut(BaseModel):
    version: int
    created_at: datetime
    created_by: str
    running: bool


class DesignOut(BaseModel):
    revision: int
    findings: list[FindingOut]
    changes: list[ChangeOut]  # trống khi chưa có bản nào chạy
    releases: list[ReleaseOut]  # mới nhất trước
    sources: Literal["fake"]  # phần mềm nguồn thật có từ lát 2


class RevisionIn(BaseModel):
    revision: int


class FileIn(RevisionIn):
    doc: dict


def design_out(session: Session, business: Business) -> DesignOut:
    draft = session.get(Draft, business.id)
    running = running_release(session, live_instance(session, business))
    releases = session.execute(sa.select(Release.version, Release.created_at, Release.created_by)
                               .where(Release.business_id == business.id).order_by(Release.version.desc()))
    return DesignOut(
        revision=draft.revision,
        findings=[FindingOut(**asdict(f)) for f in check(draft.doc, load_catalog())],
        changes=[ChangeOut(**asdict(c)) for c in changes(running.doc, draft.doc)] if running else [],
        releases=[ReleaseOut(version=v, created_at=at, created_by=by, running=running is not None and v == running.version)
                  for v, at, by in releases],
        sources="fake",
    )


def _refuse(message: str, problems: list[blueprint.Problem] = []) -> HTTPException:
    return HTTPException(422, {"message": message, "problems": [p.to_dict() for p in problems[:20]]})


def _replace(session: Session, business: Business, user: User, revision: int, doc: dict, source: str) -> DesignOut:
    """Thay cả bản nháp. Sai hình dạng thì từ chối; sai nội dung thì vẫn lưu, vì nháp là để sửa dần."""
    try:
        text = json.dumps(doc, ensure_ascii=False, allow_nan=False)
        text.encode()
    except ValueError:
        raise _refuse("File có ký tự hoặc con số không lưu được") from None
    if "\\u0000" in text:  # json.dumps viết ký tự 0 thành \\u0000
        raise _refuse("File có ký tự không lưu được")
    try:
        doc = blueprint.upgrade(doc)
    except blueprint.CannotUpgrade:
        raise _refuse("Đây không phải file bản thiết kế, hoặc file của phiên bản không đọc được") from None
    if isinstance(doc.get("business"), dict):
        doc["business"]["name"] = business.name  # hay gặp: nạp file mẫu hoặc file của doanh nghiệp khác
    if problems := blueprint.validate(doc):
        raise _refuse("File không đúng dạng bản thiết kế", problems)

    draft = session.get(Draft, business.id, with_for_update=True, populate_existing=True)
    if draft.revision != revision:
        raise HTTPException(409, "Đã có người sửa bản thiết kế này. Hãy tải bản mới nhất xuống rồi sửa lại")
    draft.doc, draft.schema_version, draft.revision = doc, doc["schema_version"], revision + 1
    audit.record(session, user.email, "design.replaced", business.id,
                 {"revision": draft.revision, "from": source, "content_hash": blueprint.content_hash(doc)})
    session.commit()
    return design_out(session, business)


def _file(doc: dict, name: str) -> Response:
    return Response(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}.json"'})


@router.get("/design")
def get_design(slug: str, session: SessionDep, user: CurrentUser) -> DesignOut:
    return design_out(session, load_business(session, slug, user))


@router.get("/design/file")
def download_draft(slug: str, session: SessionDep, user: CurrentUser) -> Response:
    business = load_business(session, slug, user)
    return _file(session.get(Draft, business.id).doc, f"{slug}-ban-nhap")


@router.put("/design/file")
def upload_draft(slug: str, body: FileIn, session: SessionDep, user: CurrentUser,
                 _: Annotated[None, Depends(check_size)]) -> DesignOut:
    business = load_business(session, slug, user, "edit")
    return _replace(session, business, user, body.revision, body.doc, "file")


@router.post("/design/example")
def use_example(slug: str, body: RevisionIn, session: SessionDep, user: CurrentUser) -> DesignOut:
    """Thay bản nháp bằng ví dụ đầy đủ, để BA có cái mà sửa thay vì viết từ trang trắng."""
    business = load_business(session, slug, user, "edit")
    return _replace(session, business, user, body.revision, blueprint.load_example("minh-phat"), "example")


@router.get("/releases/{version}/file")
def download_release(slug: str, version: int, session: SessionDep, user: CurrentUser) -> Response:
    business = load_business(session, slug, user)
    doc = session.scalar(sa.select(Release.doc).where(Release.business_id == business.id, Release.version == version))
    if doc is None:
        raise HTTPException(404, f"Không có bản {version}")
    return _file(doc, f"{slug}-ban-{version}")
