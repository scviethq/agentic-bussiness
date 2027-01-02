"""Con số doanh nghiệp tự đặt, lịch chạy, và đường dẫn để nạp file. Số liệu chỉ nằm ở bản chạy: Studio hỏi, hiện, và gửi lệnh đổi, không giữ lại."""
import hashlib
import secrets
from datetime import datetime
from typing import Annotated, Any

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Request
from login import clean_email, hash_token, new_token
from pydantic import AwareDatetime, BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from control import audit
from control.api_common import CurrentUser, SessionDep, has_bad_char, live_instance, load_business, require_user, running_release
from control.models import Business, BusinessMember, Draft, Instance, User
from control.operations import STATUS_WORDS
from control.provisioning.starter import InstanceRefused
from control.users import link_url
from deploy_driver.versions import is_newer

BEFORE = "0.4.0"  # tới phiên bản này thì bản chạy chưa nhận các lệnh ở đây
BEFORE_PEOPLE = "0.5.0"  # tới phiên bản này thì bản chạy chưa có đăng nhập

router = APIRouter(prefix="/api/businesses/{slug}", dependencies=[Depends(require_user)])


class ConfigOut(BaseModel):
    available: bool
    reason: str | None  # vì sao chưa xem được
    others: bool = False  # có tài khoản khác xác nhận được không
    held: list[str] = []  # tham số mà bản nháp đổi mặc định nhưng doanh nghiệp đã tự đặt số, nên mặc định mới không có tác dụng
    state: dict | None = None


class ChangeIn(BaseModel):
    param: str = Field(max_length=100)
    org_unit_id: str | None = Field(None, max_length=100)
    value: bool | int | Annotated[float, Field(allow_inf_nan=False)] | Annotated[str, Field(max_length=100)] | None


class ProposeIn(BaseModel):
    changes: list[ChangeIn] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=500)
    base: int
    effective_at: AwareDatetime | None = None


class HolidaysIn(BaseModel):
    days: dict[str, Annotated[str, Field(max_length=100)]] = Field(max_length=400)
    reason: str = Field(min_length=1, max_length=500)
    base: int


class DecisionIn(BaseModel):
    approve: bool
    note: str = Field("", max_length=500)


class FilesOut(BaseModel):
    available: bool
    reason: str | None
    files: list[dict] = []  # mỗi loại dữ liệu lấy từ file, kèm vài lần nạp gần nhất


class ScheduleOut(BaseModel):
    available: bool
    reason: str | None
    state: dict | None = None  # duties: lần tới của từng việc; past: các lần gần nhất


class LinkIn(BaseModel):
    system_id: str = Field(max_length=100)
    entity: str = Field(max_length=100)


class LinkOut(BaseModel):
    url: str
    expires_at: datetime


class InviteIn(BaseModel):
    email: str = Field(max_length=300)
    name: str = Field(max_length=300)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return clean_email(v)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not 1 <= len(v) <= 120 or has_bad_char(v):
            raise ValueError("Tên phải dài từ 1 đến 120 ký tự, không xuống dòng")
        return v


class InviteOut(BaseModel):
    link: str
    hours: int


def not_ready(session: Session, inst: Instance, before: str = BEFORE) -> str | None:
    """Vì sao chưa gửi được lệnh cho bản chạy này. None là gửi được."""
    if running_release(session, inst) is None:
        return "Doanh nghiệp chưa phát hành bản nào"
    if inst.operation is not None:
        return "Đang có thao tác khác trên bản chạy này, hãy chờ xong"
    if inst.status != "running":
        return f"Bản chạy đang {STATUS_WORDS[inst.status]}"
    if not is_newer(inst.bundle_version, before):
        return f"Bản chạy đang ở phiên bản {inst.bundle_version}, chưa có phần này. Hãy bấm Nâng cấp trước"
    return None


def others(session: Session, business: Business, user: User) -> bool:
    """Có tài khoản nào khác, đang dùng, được đổi con số ở doanh nghiệp này không."""
    member = sa.select(BusinessMember).where(BusinessMember.user_id == User.id, BusinessMember.business_id == business.id, BusinessMember.can_operate)
    return bool(session.scalar(sa.select(sa.exists().where(
        User.id != user.id, User.active, User.password_hash.is_not(None), sa.or_(User.is_admin, member.exists())))))


def held(state: dict, running: dict, draft: dict) -> list[str]:
    before, after = running.get("params", {}), draft.get("params", {})
    return [p["label"] for p in state["params"] if (p["version"] is not None or p["units"])
            and p["param"] in before and p["param"] in after and before[p["param"]]["default"] != after[p["param"]]["default"]]


def ask(request: Request, session: Session, inst: Instance, command: str, args: dict) -> Any:
    """Gửi lệnh cho bản chạy. Bản chạy từ chối thì nói lại đúng câu của nó."""
    instance_id = str(inst.id)
    session.commit()
    session.close()  # đừng giữ kết nối CSDL trong lúc chờ bản chạy
    try:
        return request.app.state.starter.ask(instance_id, command, args)
    except InstanceRefused as e:
        raise HTTPException(409 if e.asked_wrong else 503, str(e)) from e
    except ConnectionError as e:
        raise HTTPException(503, "Bộ phận triển khai chưa sẵn sàng, hãy thử lại sau ít phút") from e


def _change(slug: str, session: Session, user: User, request: Request, command: str, args: dict, note: dict) -> ConfigOut:
    business = load_business(session, slug, user, "operate")
    inst = live_instance(session, business)
    if reason := not_ready(session, inst):
        raise HTTPException(409, reason)
    business_id, running, draft = business.id, running_release(session, inst).doc, session.get(Draft, business.id).doc
    company = others(session, business, user)
    if command == "config.propose":
        args["others"] = company
    state = ask(request, session, inst, command, {"by": user.email, **args})
    # Ghi sau khi bản chạy đã nhận. Bản chạy có nhật ký riêng của nó, nên mất dòng này cũng không mất dấu.
    audit.record(session, user.email, f"{command}d" if command == "config.propose" else command, business_id, note)
    session.commit()
    return ConfigOut(available=True, reason=None, others=company, held=held(state, running, draft), state=state)


@router.get("/config")
def get_config(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> ConfigOut:
    business = load_business(session, slug, user)
    inst = live_instance(session, business)
    if reason := not_ready(session, inst):
        return ConfigOut(available=False, reason=reason)
    running, draft, company = running_release(session, inst).doc, session.get(Draft, business.id).doc, others(session, business, user)
    try:
        state = ask(request, session, inst, "config.state", {})
    except HTTPException as e:
        return ConfigOut(available=False, reason=e.detail)
    return ConfigOut(available=True, reason=None, others=company, held=held(state, running, draft), state=state)


@router.post("/config")
def propose(slug: str, body: ProposeIn, session: SessionDep, user: CurrentUser, request: Request) -> ConfigOut:
    return _change(slug, session, user, request, "config.propose", body.model_dump(mode="json"),
                   {"params": [c.param for c in body.changes], "reason": body.reason})


@router.post("/config/holidays")
def set_holidays(slug: str, body: HolidaysIn, session: SessionDep, user: CurrentUser, request: Request) -> ConfigOut:
    return _change(slug, session, user, request, "config.holidays", body.model_dump(), {"days": len(body.days), "reason": body.reason})


@router.post("/config/{no}/decision")
def decide(slug: str, no: int, body: DecisionIn, session: SessionDep, user: CurrentUser, request: Request) -> ConfigOut:
    return _change(slug, session, user, request, "config.decide", {"no": no, **body.model_dump()}, {"no": no, "approve": body.approve, "note": body.note})


@router.get("/files")
def get_files(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> FilesOut:
    inst = live_instance(session, load_business(session, slug, user))
    if reason := not_ready(session, inst):
        return FilesOut(available=False, reason=reason)
    try:
        return FilesOut(available=True, reason=None, files=ask(request, session, inst, "files.state", {}))
    except HTTPException as e:
        return FilesOut(available=False, reason=e.detail)


@router.get("/schedule")
def get_schedule(slug: str, session: SessionDep, user: CurrentUser, request: Request) -> ScheduleOut:
    inst = live_instance(session, load_business(session, slug, user))
    if reason := not_ready(session, inst):
        return ScheduleOut(available=False, reason=reason)
    try:
        return ScheduleOut(available=True, reason=None, state=ask(request, session, inst, "schedule.state", {}))
    except HTTPException as e:
        return ScheduleOut(available=False, reason=e.detail)


@router.post("/files/link")
def file_link(slug: str, body: LinkIn, session: SessionDep, user: CurrentUser, request: Request) -> LinkOut:
    """Đường dẫn dùng một lần, mở thẳng trang nạp file ở bản chạy. File không đi qua Studio."""
    business = load_business(session, slug, user, "operate")
    inst = live_instance(session, business)
    if reason := not_ready(session, inst):
        raise HTTPException(409, reason)
    business_id, url, token = business.id, inst.url, secrets.token_urlsafe(32)
    # Lệnh gửi đi có nằm lại trong lịch sử của Temporal, nên chỉ gửi mã băm.
    made = ask(request, session, inst, "upload.link", {"by": user.email, "token_hash": hashlib.sha256(token.encode()).hexdigest(), **body.model_dump()})
    audit.record(session, user.email, "file.link", business_id, body.model_dump())
    session.commit()
    return LinkOut(url=f"{url}/nap-file.html#{token}", expires_at=made["expires_at"])


@router.post("/admin-link")
def invite_admin(slug: str, body: InviteIn, session: SessionDep, user: CurrentUser, request: Request) -> InviteOut:
    """Mời quản trị của doanh nghiệp, hoặc cấp lại đường dẫn cho họ. Từ đó họ tự thêm người khác trong Workspace."""
    business = load_business(session, slug, user, "operate")
    inst = live_instance(session, business)
    if reason := not_ready(session, inst, BEFORE_PEOPLE):
        raise HTTPException(409, reason)
    business_id, url, token = business.id, inst.url, new_token()
    made = ask(request, session, inst, "admin.invite", {"by": user.email, "token_hash": hash_token(token), **body.model_dump()})
    audit.record(session, user.email, "instance.admin_invited", business_id, {"email": body.email})
    session.commit()
    return InviteOut(link=link_url(url, token), hours=made["hours"])
