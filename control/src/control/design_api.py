"""Bản thiết kế của một doanh nghiệp: nạp, tải xuống, kiểm, so với bản đang chạy, phát hành, chạy thử."""
import copy
import json
import logging
import re
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

import blueprint
import sqlalchemy as sa
from core.catalog import file_feeds, load_catalog
from core.changes import changes
from core.checks import Finding, check
from core.checks.flows import available
from core.simulate import rehearse, test_results
from core.trial import trial_flows
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from control import audit, rehearsal, screens, templates
from control.api_common import (
    BusinessOut,
    CurrentUser,
    SessionDep,
    business_out,
    has_run,
    live_instance,
    load_business,
    require_user,
    running_release,
    unanswered,
    start_after_commit,
)
from control.models import Business, Deployment, Draft, Instance, Release, User
from control.operations import STATUS_WORDS, begin_operation, lock_idle
from control.provisioning.starter import InstanceRefused
from deploy_driver.versions import is_newer

MAX_BYTES = 1_000_000  # nginx của Studio cũng chặn ở 1 MB


def check_size(request: Request) -> None:
    size = request.headers.get("content-length", "")
    if size.isascii() and size.isdigit() and int(size) > MAX_BYTES:
        raise HTTPException(413, "File lớn hơn 1 MB")


router = APIRouter(prefix="/api/businesses/{slug}", dependencies=[Depends(require_user)])


def findings(doc: dict) -> list[Finding]:
    """Kiểm bản thiết kế. Bộ kiểm tra tự hỏng thì coi là một lỗi phải sửa: bản nháp đã lưu mà trang không mở được
    nữa thì BA không còn đường nào để sửa."""
    try:
        return check(doc, load_catalog())
    except Exception:
        logging.exception("Bộ kiểm tra bản thiết kế bị hỏng")
        return [Finding("K00", "Chưa kiểm được bản thiết kế này, do lỗi trong phần mềm. Hãy hoàn lại phần vừa sửa "
                               "và báo cho đội phần mềm", True)]


class FindingOut(BaseModel):
    code: str
    message: str
    blocking: bool


class DetailOut(BaseModel):
    where: str
    before: str | None
    after: str | None


class ChangeOut(BaseModel):
    section: str
    name: str
    kind: Literal["added", "changed", "removed"]
    details: list[DetailOut]
    more: int


class ReleaseOut(BaseModel):
    version: int
    created_at: datetime
    created_by: str
    running: bool
    reason: str | None  # lần gần nhất dùng lại bản này là vì sao


class FollowedOut(BaseModel):
    """Mẫu ngành mà bản nháp đang theo."""
    key: str
    name: str
    version: int
    latest: int


class DesignOut(BaseModel):
    revision: int
    template: FollowedOut | None
    findings: list[FindingOut]
    changes: list[ChangeOut]  # trống khi chưa có bản nào chạy
    releases: list[ReleaseOut]  # mới nhất trước
    unanswered: int | None  # bản đã gửi mà không biết bản chạy nhận chưa; lần Chạy lại, Khôi phục tới sẽ gửi lại nó
    sources: Literal["fake"]  # phần mềm nguồn thật có từ lát 2


class RevisionIn(BaseModel):
    revision: int


class FileIn(RevisionIn):
    doc: dict


def followed(draft: Draft) -> FollowedOut | None:
    template = templates.find(draft.template_key, draft.template_version)
    return template and FollowedOut(key=template.key, name=template.name, version=template.version, latest=templates.find(template.key).version)


def keep_locks(draft: Draft, doc: dict) -> None:
    """Phần mẫu đã khóa thì nháp phải giữ nguyên như mẫu, dù sửa bằng đường nào."""
    template = templates.find(draft.template_key, draft.template_version)
    if template and (names := templates.broken_locks(template, doc)):
        raise _refuse(f"Mẫu ngành {template.name} khóa {', '.join(f'“{n}”' for n in names)}, không sửa hay bỏ được. "
                      "Cần khác đi thì bấm Thôi theo mẫu ở trang So với mẫu")


def design_out(session: Session, business: Business) -> DesignOut:
    draft = session.get(Draft, business.id)
    inst = live_instance(session, business)
    running = running_release(session, inst)
    releases = session.execute(sa.select(Release.version, Release.created_at, Release.created_by)
                               .where(Release.business_id == business.id).order_by(Release.version.desc()))
    why = dict(session.execute(sa.select(Release.version, Deployment.reason).join(Deployment, Deployment.release_id == Release.id)
                               .where(Release.business_id == business.id, Deployment.reason.is_not(None)).order_by(Deployment.seq)).all())
    return DesignOut(
        revision=draft.revision,
        template=followed(draft),
        findings=[FindingOut(**asdict(f)) for f in findings(draft.doc)],
        changes=[ChangeOut(**asdict(c)) for c in changes(running.doc, draft.doc)] if running else [],
        releases=[ReleaseOut(version=v, created_at=at, created_by=by, running=running is not None and v == running.version,
                             reason=why.get(v))
                  for v, at, by in releases],
        unanswered=unanswered(session, inst),
        sources="fake",
    )


def _refuse(message: str, problems: list[blueprint.Problem] = []) -> HTTPException:
    return HTTPException(422, {"message": message, "problems": [p.to_dict() for p in problems[:20]]})


def storable(value: object) -> int:
    """Từ chối thứ PostgreSQL không lưu được. Trả độ dài khi viết ra."""
    try:
        text = json.dumps(value, ensure_ascii=False, allow_nan=False)
        size = len(text.encode())
    except ValueError:
        raise _refuse("Có ký tự hoặc con số không lưu được") from None
    if "\\u0000" in text:  # json.dumps viết ký tự 0 thành \\u0000
        raise _refuse("Có ký tự không lưu được")
    return size


def _replace(session: Session, business: Business, user: User, revision: int, doc: dict, source: str) -> DesignOut:
    """Thay cả bản nháp. Sai hình dạng thì từ chối; sai nội dung thì vẫn lưu, vì nháp là để sửa dần."""
    storable(doc)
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
    keep_locks(draft, doc)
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


class DocOut(BaseModel):
    revision: int
    doc: dict


Section = Literal["business", "org_units", "systems", "module_instances", "roles", "data_objects", "params", "param_checks",
                  "rules", "workflows", "agents", "ai", "views", "tests", "layout"]
WHOLE = {"business", "ai"}  # hai phần này là một phần tử, không có khóa bên trong
NAMES = ("name", "label", "code")


class EditIn(BaseModel):
    section: Section
    key: str | None = Field(None, max_length=200)
    before: Any = None  # nội dung người sửa đã thấy; trống là chưa có phần tử này
    value: Any = None  # trống là bỏ phần tử


class EditsIn(BaseModel):
    edits: list[EditIn] = Field(min_length=1, max_length=200)


def _apply(doc: dict, edit: EditIn) -> None:
    whole = edit.section in WHOLE
    if whole == (edit.key is not None):
        raise _refuse("Chưa rõ đang sửa phần tử nào")
    held, key = (doc, edit.section) if whole else (doc.get(edit.section, {}), edit.key)
    now = held.get(key)
    if now == edit.value:
        return  # mạng đứt rồi bấm lưu lại
    if now != edit.before:
        shown = now or edit.value or edit.before
        name = next((shown[n] for n in NAMES if isinstance(shown, dict) and isinstance(shown.get(n), str)), key)
        raise HTTPException(409, f"“{name}” vừa có người khác sửa. Hãy xem bản của họ rồi sửa lại")
    if edit.value is None:
        del held[key]
    else:
        held[key] = edit.value
    if not whole:
        doc[edit.section] = held


@router.get("/design/doc")
def get_doc(slug: str, session: SessionDep, user: CurrentUser) -> DocOut:
    draft = session.get(Draft, load_business(session, slug, user).id)
    return DocOut(revision=draft.revision, doc=draft.doc)


@router.get("/design/preview/{view_id}")
def preview_view(slug: str, view_id: str, session: SessionDep, user: CurrentUser) -> dict:
    """Màn hình trong bản nháp, vẽ bằng số liệu mẫu. Không chạm vào phần mềm nào của doanh nghiệp."""
    doc = session.get(Draft, load_business(session, slug, user).id).doc
    if view_id not in doc.get("views", {}):
        raise HTTPException(404, "Bản nháp không còn màn hình này")
    return screens.preview(doc, view_id)


class TestsOut(BaseModel):
    results: dict[str, list[str]]  # kịch bản nào ra khác mong đợi ở đâu; rỗng là đạt. Kịch bản chưa chạy được thì không có mặt


@router.get("/design/tests")
def run_scenarios(slug: str, session: SessionDep, user: CurrentUser) -> TestsOut:
    return TestsOut(results=scenarios(session.get(Draft, load_business(session, slug, user).id).doc))


def scenarios(doc: dict) -> dict[str, list[str]]:
    # Luồng còn sai (thiếu nhánh, vòng lặp) thì chạy thử có thể không dừng.
    broken = any(f.blocking and f.code != "K25" for f in findings(doc))
    return test_results(doc, flows=not broken)


class RuleTrialIn(BaseModel):
    rule: dict  # quy tắc đang gõ, có thể chưa lưu
    input: dict[str, Any] = Field(default_factory=dict, max_length=50)
    facts: dict[str, Any] = Field(default_factory=dict, max_length=50)
    params: dict[str, Any] = Field(default_factory=dict, max_length=200)


class RuleTrialOut(BaseModel):
    action: str | None
    levels: list[list[str]]
    row: int | None
    values: dict[str, Any]
    triggered: bool | None
    missing: str | None
    error: str | None


@router.post("/design/rule-trial")
def try_rule(slug: str, body: RuleTrialIn, session: SessionDep, user: CurrentUser, _: Annotated[None, Depends(check_size)]) -> RuleTrialOut:
    """Hỏi thử một quy tắc. Chỉ tính, không lưu gì, nên người chỉ được xem cũng dùng được."""
    doc = session.get(Draft, load_business(session, slug, user).id).doc
    if problems := blueprint.validate({**doc, "rules": {"rule_thu": body.rule}}):
        raise _refuse("Quy tắc còn chỗ điền chưa đúng", problems)
    return RuleTrialOut(**rehearsal.try_rule(doc, body.rule, body.input, body.facts, body.params))


class FlowIn(BaseModel):
    workflow: dict  # luồng đang vẽ, có thể chưa lưu


class FlowCheckIn(FlowIn):
    workflow_id: str = Field(pattern=r"^wf_[a-z0-9][a-z0-9_]{0,39}$")


class FlowCheckOut(BaseModel):
    have: dict[str, list[str]]  # tới mỗi bước thì những bước nào chắc chắn đã xong
    findings: list[FindingOut]


def _with_flow(session: Session, slug: str, user: User, key: str, flow: dict) -> tuple[dict, list[blueprint.Problem]]:
    doc = session.get(Draft, load_business(session, slug, user).id).doc
    doc = {**doc, "workflows": {**doc.get("workflows", {}), key: flow}}
    return doc, blueprint.validate(doc)


@router.post("/design/flow-check")
def check_flow(slug: str, body: FlowCheckIn, session: SessionDep, user: CurrentUser, _: Annotated[None, Depends(check_size)]) -> FlowCheckOut:
    """Xét luồng đang vẽ: chỗ nào hỏng, và bước nào dùng được dữ liệu của bước nào. Không lưu gì."""
    doc, problems = _with_flow(session, slug, user, body.workflow_id, body.workflow)
    if problems:
        at = f"workflows.{body.workflow_id}"
        return FlowCheckOut(have={}, findings=[FindingOut(code="K00", message=p.message, blocking=True) for p in problems[:20] if p.path.startswith(at)])
    mine = re.compile(rf"^{body.workflow_id}(?![a-z0-9_])")
    return FlowCheckOut(have={k: sorted(v) for k, v in available(body.workflow).items()},
                        findings=[FindingOut(**asdict(f)) for f in findings(doc) if f.blocking and mine.match(f.message)])


class AnswerIn(BaseModel):
    outcome: str | None = None
    data: dict[str, Any] = Field(default_factory=dict, max_length=100)


class FlowTrialIn(FlowIn):
    input: dict[str, Any] = Field(default_factory=dict, max_length=50)
    answers: dict[str, AnswerIn] = Field(default_factory=dict, max_length=200)
    facts: dict[str, dict[str, Any]] = Field(default_factory=dict, max_length=50)
    params: dict[str, Any] = Field(default_factory=dict, max_length=200)


class WalkedOut(BaseModel):
    step: str
    to: str
    data: dict[str, Any]


class FlowTrialOut(BaseModel):
    path: list[WalkedOut]
    asks: str | None
    missing: str | None
    end: str | None
    result: str | None
    reason: str | None
    error: str | None


@router.post("/design/flow-trial")
def try_flow(slug: str, body: FlowTrialIn, session: SessionDep, user: CurrentUser, _: Annotated[None, Depends(check_size)]) -> FlowTrialOut:
    """Đi thử một tình huống bằng câu trả lời giả. Chỉ tính, không chạm phần mềm nào, không lưu gì."""
    doc, problems = _with_flow(session, slug, user, "wf_thu", body.workflow)
    if problems:
        raise _refuse("Luồng còn chỗ điền chưa đúng", problems)
    answers = {k: a.model_dump(exclude_none=True) for k, a in body.answers.items()}
    return FlowTrialOut(**rehearse(doc, body.workflow, body.input, answers, body.facts, body.params))


@router.patch("/design/items")
def edit_items(slug: str, body: EditsIn, session: SessionDep, user: CurrentUser,
               _: Annotated[None, Depends(check_size)]) -> DocOut:
    """Sửa vài phần tử của bản nháp, được cả hoặc không. Xung đột xét theo từng phần tử, nên hai người sửa hai chỗ khác nhau
    không chặn nhau."""
    return save_edits(session, load_business(session, slug, user, "edit"), user, body.edits)


def edited(doc: dict, edits: list[EditIn]) -> dict:
    doc = copy.deepcopy(doc)
    for edit in edits:
        _apply(doc, edit)
    return doc


def save_edits(session: Session, business: Business, user: User, edits: list[EditIn], revision: int | None = None, **why: str) -> DocOut:
    """`revision`: chỉ lưu khi bản nháp còn đúng bản này. `why`: ghi thêm vào nhật ký."""
    draft = session.get(Draft, business.id, with_for_update=True, populate_existing=True)
    if revision is not None and draft.revision != revision:
        raise HTTPException(409, "Bản nháp đã đổi kể từ lúc trợ lý đọc. Hãy hỏi lại để có đề xuất mới")
    doc = edited(draft.doc, edits)
    if isinstance(doc.get("business"), dict):
        doc["business"]["name"] = business.name
    if storable(doc) > MAX_BYTES:
        raise HTTPException(413, "Bản thiết kế lớn hơn 1 MB")
    if problems := blueprint.validate(doc):
        raise _refuse("Chưa lưu được, có chỗ điền chưa đúng", problems)
    if doc != draft.doc:
        keep_locks(draft, doc)
        draft.doc, draft.revision = doc, draft.revision + 1
        audit.record(session, user.email, "design.edited", business.id,
                     {"revision": draft.revision, "items": [f"{e.section}/{e.key}" if e.key else e.section for e in edits],
                      "content_hash": blueprint.content_hash(doc), **why})
    out = DocOut(revision=draft.revision, doc=draft.doc)
    session.commit()
    return out


@router.get("/releases/{version}/file")
def download_release(slug: str, version: int, session: SessionDep, user: CurrentUser) -> Response:
    business = load_business(session, slug, user)
    doc = session.scalar(sa.select(Release.doc).where(Release.business_id == business.id, Release.version == version))
    if doc is None:
        raise HTTPException(404, f"Không có bản {version}")
    return _file(doc, f"{slug}-ban-{version}")


class PublishIn(BaseModel):
    revision: int | None = None  # lần sửa của bản nháp mà người bấm đang nhìn
    version: int | None = None  # trống: phát hành bản nháp; có số: dùng lại bản đó
    reason: str = Field("", max_length=500)

    @model_validator(mode="after")
    def _say_why(self):
        self.reason = self.reason.strip()
        if self.version is not None and not self.reason:
            raise ValueError("Hãy ghi lý do dùng lại bản cũ")
        return self


#: Đang ở trạng thái này thì phát hành là thao tác nào.
HOW = {"draft": "provision", "error": "provision", "running": "release"}
FIRST = {"paused": "Hãy bấm Chạy lại trước", "removed": "Hãy bấm Dựng lại trước"}


def _from_draft(session: Session, business: Business, running: Release | None, user: User, revision: int | None,
                lost: bool) -> Release:
    draft = session.get(Draft, business.id)
    if revision is not None and draft.revision != revision:
        raise HTTPException(409, "Bản nháp vừa có người sửa. Hãy xem lại các khác biệt rồi bấm Phát hành lần nữa")
    if errors := [f for f in findings(draft.doc) if f.blocking]:
        raise HTTPException(422, {"message": f"Bản thiết kế còn {len(errors)} lỗi phải sửa",
                                  "findings": [asdict(f) for f in errors]})
    content = blueprint.content_hash(draft.doc)
    if running and running.content_hash == content:
        if lost:
            return running
        raise HTTPException(409, "Bản nháp giống bản đang chạy, không có gì để phát hành")
    newest = session.scalars(sa.select(Release).where(Release.business_id == business.id)
                             .order_by(Release.version.desc()).limit(1)).one_or_none()
    if newest and newest.content_hash == content:
        return newest  # lần trước chưa gửi được: gửi lại đúng bản ấy
    business.release_version += 1
    release = Release(business_id=business.id, version=business.release_version, doc=draft.doc,
                      schema_version=draft.schema_version, content_hash=content, draft_revision=draft.revision,
                      template_key=draft.template_key, template_version=draft.template_version, created_by=user.email)
    session.add(release)
    session.flush()
    return release


def _old(session: Session, business: Business, running: Release | None, version: int, lost: bool) -> Release:
    release = session.scalars(sa.select(Release).where(Release.business_id == business.id,
                                                       Release.version == version)).one_or_none()
    if release is None:
        raise HTTPException(404, f"Không có bản {version}")
    if running and running.version == version and not lost:
        raise HTTPException(409, f"Bản {version} đang chạy")
    return release


def _queue(session: Session, business: Business, inst: Instance, release: Release, reason: str | None = None) -> Deployment:
    """Thêm một lần gửi. Số thứ tự luôn tăng, kể cả khi dùng lại bản cũ, vì bản chạy chỉ nhận số lớn hơn."""
    before = sa.select(sa.exists().where(Deployment.instance_id == inst.id, Deployment.release_id == release.id,
                                         Deployment.result.startswith("accepted")))
    seq = (session.scalar(sa.select(sa.func.max(Deployment.seq)).where(Deployment.instance_id == inst.id)) or 0) + 1
    now = datetime.now(UTC)
    payload = {"seq": seq, "version": release.version, "instance_id": str(inst.id), "issued_at": now.isoformat(),
               "slug": business.slug, "blueprint": release.doc}
    if session.scalar(before):
        payload["accepted_before"] = True
    sending = Deployment(instance_id=inst.id, release_id=release.id, seq=seq, payload=payload, created_at=now, reason=reason)
    session.add(sending)
    return sending


@router.post("/publish", status_code=202)
def publish(slug: str, session: SessionDep, user: CurrentUser, request: Request, body: PublishIn | None = None) -> BusinessOut:
    settings = request.app.state.settings
    business = load_business(session, slug, user, "publish")
    inst = live_instance(session, business)
    lock_idle(session, inst)
    if inst.status not in HOW:
        raise HTTPException(409, FIRST[inst.status])
    session.refresh(business)  # số bản có thể vừa tăng trong lúc chờ khóa
    running = running_release(session, inst)
    version = body.version if body else None
    # Lần gửi trước không rõ kết quả thì được gửi lại cả bản đang chạy: số thứ tự lớn hơn nên bỏ được lần gửi treo ấy.
    lost = unanswered(session, inst) is not None
    release = (_from_draft(session, business, running, user, body.revision if body else None, lost) if version is None
               else _old(session, business, running, version, lost))
    reason = body.reason if version is not None else None
    sending = _queue(session, business, inst, release, reason)
    begin_operation(session, inst, HOW[inst.status], allowed=set(HOW),
                    args={"version": release.version, "running": running and running.version})
    if inst.operation == "provision" and not has_run(session, inst):
        inst.bundle_version = settings.bundle_version  # chưa có dữ liệu gì: dùng phần mềm mới nhất
    audit.record(session, user.email, "business.published", business.id,
                 {"version": release.version, "seq": sending.seq, "content_hash": release.content_hash,
                  "again": version is not None, **({"reason": reason} if reason else {})})
    session.commit()
    start_after_commit(request, inst)
    return business_out(session, business, settings, user)


# ---- chạy thử một đơn

NO_ENGINE = "0.3.0"  # tới phiên bản này thì bản chạy chưa có bộ máy chạy luồng


class TrialFieldOut(BaseModel):
    name: str
    label: str
    type: Literal["number", "percent", "money", "boolean"]
    required: bool


class TrialFlowOut(BaseModel):
    workflow_id: str
    name: str
    fields: list[TrialFieldOut]


class TrialOfferOut(BaseModel):
    available: bool
    reason: str | None
    flows: list[TrialFlowOut]
    customer_from_file: bool = False  # công nợ lấy từ file, nên phải thử với một khách có trong file


class TrialIn(BaseModel):
    workflow_id: str = Field(max_length=100)
    values: dict[str, bool | Annotated[int, Field(ge=-10**15, le=10**15)] | Annotated[float, Field(ge=-1e15, le=1e15)]] = Field(max_length=50)
    customer_id: str | None = Field(None, max_length=100)  # một khách có trong file đã nạp; trống là khách thử


class TrialLineOut(BaseModel):
    at: datetime
    step: str | None
    text: str


class TrialOut(BaseModel):
    status: Literal["done", "stopped", "cancelled"]
    lines: list[TrialLineOut]


def _offer(session: Session, inst: Instance) -> TrialOfferOut:
    release = running_release(session, inst)
    flows = [TrialFlowOut(**asdict(f)) for f in trial_flows(release.doc)] if release else []
    reason = None
    if release is None:
        reason = "Doanh nghiệp chưa phát hành bản nào nên chưa chạy thử được"
    elif inst.operation is not None:
        reason = "Đang có thao tác khác trên bản chạy này, chờ xong rồi chạy thử"
    elif inst.status != "running":
        reason = f"Bản chạy đang {STATUS_WORDS[inst.status]} nên chưa chạy thử được"
    elif not is_newer(inst.bundle_version, NO_ENGINE):
        reason = f"Bản chạy đang ở phiên bản {inst.bundle_version}, chưa có phần chạy luồng. Hãy bấm Nâng cấp trước"
    elif not flows:
        reason = "Bản đang chạy chưa có luồng nào chạy thử được: luồng phải bắt đầu bằng tay và không có bước AI"
    feeds = file_feeds(release.doc, load_catalog()) if release else {}
    return TrialOfferOut(available=reason is None, reason=reason, flows=flows, customer_from_file=any(e == "receivable" for _, e in feeds))


@router.get("/trial")
def trial_offer(slug: str, session: SessionDep, user: CurrentUser) -> TrialOfferOut:
    return _offer(session, live_instance(session, load_business(session, slug, user)))


@router.post("/trial")
def run_trial(slug: str, body: TrialIn, session: SessionDep, user: CurrentUser, request: Request) -> TrialOut:
    business = load_business(session, slug, user, "operate")
    inst = live_instance(session, business)
    offer = _offer(session, inst)
    if not offer.available:
        raise HTTPException(409, offer.reason)
    if body.workflow_id not in {f.workflow_id for f in offer.flows}:
        raise HTTPException(422, "Luồng này không chạy thử được ở bản đang chạy")
    audit.record(session, user.email, "trial.run", business.id, body.model_dump(exclude={"customer_id"}))  # nhật ký giữ mãi nên không ghi mã khách; lịch sử lệnh thì tự xóa sau 72 giờ
    instance_id = str(inst.id)
    session.commit()
    session.close()  # đừng giữ kết nối CSDL trong lúc chờ worker
    try:
        return request.app.state.starter.ask(instance_id, "trial", body.model_dump())
    except (InstanceRefused, ConnectionError) as e:
        raise HTTPException(503, f"Chưa chạy thử được. {e}") from e
