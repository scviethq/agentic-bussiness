"""Khung trợ lý thiết kế trên Studio: hỏi, xem đề xuất, nhận hoặc bỏ. Mỗi người chỉ thấy câu hỏi của mình."""
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

import sqlalchemy as sa
from ai_gateway import scan
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from control import assist, audit, templates
from control.api_common import Admin, CurrentUser, SessionDep, load_business, require_user
from control.design_api import ChangeOut, DocOut, EditIn, FindingOut, save_edits, storable
from control.models import Assist, Business, Draft, User
from control.settings import Settings

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])
SHOWN, REMEMBERED = 20, 5  # số câu cũ hiện trên trang, và số câu trợ lý còn nhớ
PERSONAL = {"phone": "số điện thoại", "id_number": "số căn cước", "email": "email"}
MONTH = sa.text("date_trunc('month', now() AT TIME ZONE 'Asia/Ho_Chi_Minh') AT TIME ZONE 'Asia/Ho_Chi_Minh'")


class ProviderOut(BaseModel):
    id: str
    label: str
    model: str
    key: bool


class AssistantOut(BaseModel):
    key: bool  # bên đang chọn chưa có khóa thì AI giả trả lời
    provider: str | None
    providers: list[ProviderOut]
    down: str | None
    spent_vnd: int
    month_vnd: int


def _spent(session: Session) -> float:
    return session.scalar(sa.select(sa.func.coalesce(sa.func.sum(Assist.cost_vnd), 0)).where(Assist.asked_at >= MONTH))


def _status(session: Session, request: Request) -> AssistantOut:
    try:
        got, down = request.app.state.ai.call("GET", "/status", timeout=5), None
    except assist.Down as e:
        got, down = {"key": False, "provider": None, "providers": []}, str(e)
    return AssistantOut(key=got["key"], provider=got["provider"], providers=got["providers"], down=down, spent_vnd=round(_spent(session)), month_vnd=request.app.state.settings.assist_month_vnd)


@router.get("/assistant")
def get_assistant(session: SessionDep, request: Request) -> AssistantOut:
    return _status(session, request)


Provider = Literal["anthropic", "openai", "gemini"]


class KeyIn(BaseModel):
    key: SecretStr = Field(min_length=1, max_length=500)
    provider: Provider = "anthropic"


class ProviderIn(BaseModel):
    provider: Provider


@router.put("/assistant/key")
def put_key(body: KeyIn, session: SessionDep, user: Admin, request: Request) -> AssistantOut:
    """Khóa vừa lưu là khóa được dùng."""
    _ai(request, "PUT", "/key", {"key": body.key.get_secret_value(), "provider": body.provider})
    return _told(session, request, user, "assistant.key_saved", body.provider)


@router.put("/assistant/provider")
def choose_provider(body: ProviderIn, session: SessionDep, user: Admin, request: Request) -> AssistantOut:
    _ai(request, "PUT", "/provider", {"provider": body.provider})
    return _told(session, request, user, "assistant.provider_chosen", body.provider)


@router.delete("/assistant/key")
def drop_key(session: SessionDep, user: Admin, request: Request, provider: Provider = "anthropic") -> AssistantOut:
    _ai(request, "DELETE", f"/key?provider={provider}")
    return _told(session, request, user, "assistant.key_removed", provider)


def _told(session: Session, request: Request, user: User, what: str, provider: str) -> AssistantOut:
    audit.record(session, user.email, what, None, {"provider": provider})
    session.commit()
    return _status(session, request)


def _ai(request: Request, method: str, path: str, body: dict | None = None) -> None:
    try:
        request.app.state.ai.call(method, path, body, timeout=60)
    except assist.Down as e:
        raise HTTPException(409, str(e)) from e


class FailingOut(BaseModel):
    name: str
    wrong: list[str]


class ProposalOut(BaseModel):
    reason: str
    document: str | None
    clause: str | None
    changes: list[ChangeOut]
    findings: list[FindingOut]  # chỉ lỗi và lời nhắc do đề xuất này sinh ra
    tests: list[FailingOut]  # kịch bản mẫu không đạt sau khi sửa
    stale: bool  # bản nháp đã đổi từ lúc trợ lý đọc, không nhận được nữa


class TurnOut(BaseModel):
    id: uuid.UUID
    asked_at: datetime
    question: str
    status: str
    steps: list[str]
    said: str | None
    fake: bool
    proposal: ProposalOut | None
    decided: str | None


def _turn(t: Assist, revision: int) -> TurnOut:
    proposal = t.proposal and ProposalOut(**{k: v for k, v in t.proposal.items() if k != "edits"}, stale=t.decided is None and t.revision != revision)
    return TurnOut(id=t.id, asked_at=t.asked_at, question=t.question, status=t.status, steps=t.steps, said=t.said, fake=t.model == "gia",
                   proposal=proposal, decided=t.decided)


def _mine(business: Business, user: User) -> Any:
    return sa.select(Assist).where(Assist.business_id == business.id, Assist.user_id == user.id)


@router.get("/businesses/{slug}/assist")
def get_turns(slug: str, session: SessionDep, user: CurrentUser) -> list[TurnOut]:
    business = load_business(session, slug, user)
    revision = session.get(Draft, business.id).revision
    return [_turn(t, revision) for t in reversed(session.scalars(_mine(business, user).order_by(Assist.asked_at.desc()).limit(SHOWN)).all())]


class QuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=30_000)  # đủ dán một bản quy chế vài chục trang


@router.post("/businesses/{slug}/assist", status_code=202)
def ask(slug: str, body: QuestionIn, session: SessionDep, user: CurrentUser, request: Request) -> TurnOut:
    business = load_business(session, slug, user, "edit")
    settings: Settings = request.app.state.settings
    question = body.question.strip()
    if not question:
        raise HTTPException(422, "Hãy viết điều cần sửa")
    storable(question)
    if found := scan.look(question):
        kinds = ", ".join(PERSONAL[k] for k in found)
        raise HTTPException(422, f"Trong câu có chỗ trông như {kinds}. Dữ liệu cá nhân không được gửi cho AI, hãy bỏ đi rồi hỏi lại")
    if not request.app.state.ai.on:
        raise HTTPException(409, "Studio này chưa cài phần AI")
    if _spent(session) >= settings.assist_month_vnd:
        raise HTTPException(409, "Trợ lý đã dùng hết ngân sách AI của tháng này. Các trang khai vẫn dùng bình thường")
    draft = session.get(Draft, business.id)
    past = session.scalars(_mine(business, user).where(Assist.status == "done").order_by(Assist.asked_at.desc()).limit(REMEMBERED)).all()
    history = [(t.question, _remembered(t)) for t in reversed(past)]
    turn = Assist(business_id=business.id, user_id=user.id, question=question, revision=draft.revision, steps=[], cost_vnd=0)
    session.add(turn)
    audit.record(session, user.email, "assistant.asked", business.id, {"revision": draft.revision})
    try:
        session.commit()
    except IntegrityError as e:
        raise HTTPException(409, "Trợ lý đang trả lời câu trước của bạn, hãy đợi xong") from e
    request.app.state.assist_pool.submit(_work, request.app.state.session_factory, request.app.state.ai, settings, turn.id, draft.doc, history, question,
                                         templates.find(draft.template_key, draft.template_version))
    return _turn(turn, draft.revision)


def _remembered(t: Assist) -> str:
    if not t.proposal:
        return t.said or "(không có trả lời)"
    fate = {"accepted": "BA đã nhận đề xuất này", "dropped": "BA đã bỏ đề xuất này"}.get(t.decided or "", "BA chưa nhận đề xuất này, nên bản nháp chưa có nó")
    sent = [{k: e[k] for k in ("section", "key", "value")} for e in t.proposal["edits"]]
    return assist.hide(f"{t.said}\n\n[Đã đề xuất: {json.dumps(sent, ensure_ascii=False)[:4000]}. {fate}.]")


def _work(sessions: sessionmaker, ai: assist.Gateway, settings: Settings, turn_id: uuid.UUID, doc: dict, history: list, question: str,
          template: templates.Template | None) -> None:
    def save(**values: Any) -> None:
        with sessions.begin() as s:
            s.execute(sa.update(Assist).where(Assist.id == turn_id).values(**values))

    try:
        got = assist.answer(ai.ask, doc, history, question, settings.assist_max_steps, settings.assist_max_cost_vnd,
                            lambda steps, spent, model: save(steps=steps, cost_vnd=spent, model=model), template)
        save(status="failed" if got.failed else "done", said=got.said, proposal=got.proposal)
    except Exception:
        logging.exception("Trợ lý thiết kế bị hỏng")
        save(status="failed", said="Trợ lý gặp lỗi phần mềm. Hãy hỏi lại, và báo cho đội phần mềm nếu còn bị")


def give_up(sessions: sessionmaker) -> None:
    """Lúc khởi động: câu đang trả lời dở của lần chạy trước không ai làm tiếp."""
    with sessions.begin() as s:
        s.execute(sa.update(Assist).where(Assist.status == "running").values(status="failed", said="Studio vừa khởi động lại nên câu này bị ngắt. Hãy hỏi lại"))


def _open(session: Session, business: Business, user: User, turn_id: uuid.UUID) -> Assist:
    turn = session.scalars(_mine(business, user).where(Assist.id == turn_id).with_for_update()).one_or_none()
    if turn is None or turn.proposal is None:
        raise HTTPException(404, "Không có đề xuất này")
    if turn.decided:
        raise HTTPException(409, "Đề xuất này đã được nhận" if turn.decided == "accepted" else "Đề xuất này đã bị bỏ")
    return turn


@router.post("/businesses/{slug}/assist/{turn_id}/accept")
def accept(slug: str, turn_id: uuid.UUID, session: SessionDep, user: CurrentUser) -> DocOut:
    """Đưa đề xuất vào bản nháp, bằng quyền của người bấm. Chưa phát hành gì."""
    business = load_business(session, slug, user, "edit")
    turn = _open(session, business, user, turn_id)
    turn.decided, turn.decided_at = "accepted", datetime.now(UTC)
    return save_edits(session, business, user, [EditIn(**e) for e in turn.proposal["edits"]], turn.revision, assist=str(turn.id))


@router.post("/businesses/{slug}/assist/{turn_id}/drop", status_code=204)
def drop(slug: str, turn_id: uuid.UUID, session: SessionDep, user: CurrentUser) -> None:
    turn = _open(session, load_business(session, slug, user, "edit"), user, turn_id)
    turn.decided, turn.decided_at = "dropped", datetime.now(UTC)
    session.commit()
