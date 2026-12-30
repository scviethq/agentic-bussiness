"""Hỏi AI, thẻ xác nhận, và trang AI của quản trị. Khóa AI chỉ đi qua đây tới `ai-gateway`, không lưu ở đây."""
import uuid
from datetime import datetime

from engine import actions, views
from engine.ai import AiDown, AiOff
from engine.chat import MAX_TEXT, Chat
from engine.releases import current
from engine.sources import ViewSources
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr

from instance_api import work_api
from instance_api.accounts import Person
from instance_api.web import Admin, SignedIn, check_origin
from instance_api.work_api import Said, _run


class AiSaid(Said):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def run(request: Request):
            try:
                return await handle(request)
            except AiOff as e:
                raise HTTPException(409, str(e)) from e
            except AiDown as e:
                raise HTTPException(503, str(e)) from e

        return run


router = APIRouter(prefix="/api/ai", route_class=AiSaid, dependencies=[Depends(check_origin)])


class Mention(BaseModel):
    text: str = Field(min_length=2, max_length=200)
    key: str = Field(max_length=60)
    id: str = Field(max_length=200)


class Ask(BaseModel):
    conversation_id: uuid.UUID | None = None
    text: str = Field(max_length=MAX_TEXT)
    mentions: list[Mention] = Field([], max_length=10)
    picked: dict[str, str] = Field({}, max_length=20)


class Yes(BaseModel):
    yes: bool


class On(BaseModel):
    on: bool


class Key(BaseModel):
    key: SecretStr = Field(max_length=500)


class Settings(BaseModel):
    key: bool
    models: dict[str, str]
    down: str | None
    real_on_at: datetime | None
    spent: int
    calls: int
    suspect: int
    budget: int | None
    stops: bool
    near: bool


def _who(request: Request, person: Person) -> tuple[Chat, views.Viewer, ViewSources]:
    return request.app.state.chat, views.Viewer(person.id, person.trial), ViewSources(request.app.state.engine, person.trial, request.app.state.connections.adapter)


@router.get("")
def home(person: SignedIn, request: Request) -> dict:
    chat, viewer, _ = _who(request, person)
    return {"off": chat.ai.why_off(person.trial), "conversations": chat.list(viewer)}


@router.post("/ask")
def ask(body: Ask, person: SignedIn, request: Request) -> dict:
    chat, viewer, sources = _who(request, person)
    got = chat.ask(viewer, sources, str(body.conversation_id) if body.conversation_id else None, body.text, [m.model_dump() for m in body.mentions], body.picked)
    if "turn_id" in got:
        request.app.state.ai_threads.submit(chat.answer, viewer, sources, got["turn_id"])
    return got


@router.get("/conversations/{conversation_id}")
def read(conversation_id: uuid.UUID, person: SignedIn, request: Request, version: str | None = None) -> dict:
    chat, viewer, sources = _who(request, person)
    return chat.read(viewer, sources, str(conversation_id), version)


@router.delete("/conversations/{conversation_id}", status_code=204)
def remove(conversation_id: uuid.UUID, person: SignedIn, request: Request) -> None:
    chat, viewer, _ = _who(request, person)
    chat.remove(viewer, str(conversation_id))


@router.post("/cards/{card_id}")
async def decide(card_id: uuid.UUID, body: Yes, person: SignedIn, request: Request) -> dict:
    chat, viewer, sources = _who(request, person)
    want = await _run(chat.decide, viewer, str(card_id), body.yes)
    if not body.yes:
        return {"run_id": None}
    run_id = None
    try:
        if why := await _run(lambda: actions.why_not(current(chat.engine).program, sources, want["workflow_id"], person.id)):
            raise HTTPException(409, why)
        run_id = await (await work_api._desk(request.app.state)).start(want["workflow_id"], person.id, want["org_unit_id"], want["data"], want["request_id"])
    finally:
        await _run(chat.started, str(card_id), run_id)
    return {"run_id": run_id}


# ---- quản trị


def _settings(request: Request) -> Settings:
    return Settings(**request.app.state.chat.ai.status())


@router.get("/settings")
def settings(admin: Admin, request: Request) -> Settings:
    return _settings(request)


@router.put("/key")
def put_key(body: Key, admin: Admin, request: Request) -> Settings:
    request.app.state.chat.ai.put_key(body.key.get_secret_value(), admin.id)
    return _settings(request)


@router.delete("/key")
def drop_key(admin: Admin, request: Request) -> Settings:
    request.app.state.chat.ai.drop_key(admin.id)
    return _settings(request)


@router.post("/real")
def allow_real(body: On, admin: Admin, request: Request) -> Settings:
    request.app.state.chat.ai.allow_real(body.on, admin.id)
    return _settings(request)
