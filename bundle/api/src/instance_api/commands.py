"""Nhận lệnh đã ký từ trung tâm: chạy thử một đơn, xem và đổi con số, xem lịch chạy, tự xét mình, đổi khóa.

Lệnh nào ghi dữ liệu thì dùng chữ ký làm mã chống trùng: chép gói tin rồi gửi lại cũng không làm thêm lần nữa.
"""
import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, Field, ValidationError
from release_signing import InvalidReleaseSignature, SignedRelease, verify

from instance_api import watch
from instance_api.identity import engine_state
from instance_api.settings import Settings
from instance_api.uploads import files_state, make_link

VALID_FOR = timedelta(minutes=5)
CONNECT_SECONDS = 5

router = APIRouter()


class Payload(BaseModel):
    """Bản phát hành cũng ký bằng khóa này nhưng không có trường `command`, nên không dùng lẫn được."""

    command: str
    instance_id: str
    issued_at: AwareDatetime
    args: dict


class NoArgs(BaseModel):
    pass


class TrialArgs(BaseModel):
    workflow_id: str
    values: dict[str, bool | int | float]
    customer_id: str | None = None


class ChangeIn(BaseModel):
    param: str
    org_unit_id: str | None = None
    value: bool | int | Annotated[float, Field(allow_inf_nan=False)] | str | None


class By(BaseModel):
    by: str  # email tài khoản Studio


class ProposeArgs(By):
    changes: list[ChangeIn]
    others: bool
    reason: str
    base: int
    effective_at: AwareDatetime | None = None


class HolidaysArgs(By):
    days: dict[str, str]
    reason: str
    base: int


class DecideArgs(By):
    no: int
    approve: bool
    note: str = ""


class LinkArgs(By):
    system_id: str
    entity: str
    token_hash: str  # Studio giữ token; ở đây và trên đường đi chỉ có mã băm


class InviteArgs(By):
    email: str = Field(max_length=300)
    name: str = Field(min_length=1, max_length=120)
    token_hash: str = Field(pattern="^[0-9a-f]{64}$")


async def connect(settings: Settings):
    from temporalio.client import Client

    return await asyncio.wait_for(Client.connect(settings.temporal_address), CONNECT_SECONDS)


@router.post("/internal/command")
async def receive_command(body: SignedRelease, request: Request) -> Any:
    from engine.errors import NotAllowed
    from engine.releases import NoRelease

    state, settings = request.app.state, request.app.state.settings
    try:
        verify(body, settings.release_public_keys)
    except InvalidReleaseSignature as e:
        raise HTTPException(401, f"Chữ ký của lệnh không hợp lệ: {e}") from e
    if body.payload.get("instance_id") != settings.instance_id:
        raise HTTPException(403, "Lệnh này dành cho bản chạy khác")
    try:
        command = Payload.model_validate(body.payload)
        shape, work = COMMANDS[command.command]
        args = shape.model_validate(command.args)
    except (ValidationError, KeyError) as e:
        raise HTTPException(422, "Nội dung lệnh thiếu hoặc sai trường") from e
    if abs(datetime.now(command.issued_at.tzinfo) - command.issued_at) > VALID_FOR:
        raise HTTPException(403, "Lệnh đã quá 5 phút, hoặc đồng hồ của server bị lệch")
    try:
        return await work(state, args, body.signature)
    except (NotAllowed, NoRelease) as e:
        raise HTTPException(409, str(e)) from e


async def _desk(state):
    """Cửa của bộ máy. Chỉ nối khi có lệnh đầu tiên cần tới: phần lớn thời gian api không cần."""
    from engine.desk import Desk

    if await asyncio.to_thread(engine_state, state.engine, state.settings.bundle_version) != "ok":
        raise HTTPException(503, "Bộ máy chạy luồng chưa lên, hãy thử lại sau ít phút")
    try:
        if getattr(state, "temporal", None) is None:
            state.temporal = await connect(state.settings)
    except (RuntimeError, TimeoutError) as e:
        raise HTTPException(503, "Chưa nối được bộ máy chạy luồng, hãy thử lại sau ít phút") from e
    return Desk(state.engine, state.temporal)


async def _trial(state, args: TrialArgs, request_id: str) -> dict:
    from engine import trial
    from engine.sources import Sources

    desk = await _desk(state)
    sources = Sources(state.engine, state.settings.database_url)
    try:
        result = await trial.run(state.engine, desk, sources, args.workflow_id, args.values, request_id=request_id, customer_id=args.customer_id)
    finally:
        sources.close()
    return {"status": result.status, "lines": [{"at": x.at, "step": x.step, "text": x.text} for x in result.lines]}


def _config(work: Callable) -> Callable[..., Awaitable]:
    """Lệnh chỉ chạm CSDL. Trả lại toàn bộ con số sau khi làm, để màn hình khỏi hỏi thêm lần nữa."""

    async def run(state, args: BaseModel, request_id: str) -> Any:
        from engine import config

        def go():
            work(config, state.engine, args, request_id)
            return config.state(state.engine)

        return await asyncio.to_thread(go)

    return run


def _propose(config, engine, a: ProposeArgs, request_id: str) -> None:
    config.propose(engine, [config.Change(x.param, x.org_unit_id, x.value) for x in a.changes], by=a.by, others=a.others, reason=a.reason,
                   base=a.base, effective_at=a.effective_at, request_id=request_id)


async def _link(state, a: LinkArgs, request_id: str) -> dict:
    return await asyncio.to_thread(make_link, state.engine, a.system_id, a.entity, a.token_hash, a.by)


async def _invite(state, a: InviteArgs, request_id: str) -> dict:
    from engine.errors import NotAllowed
    from engine.trace import audit
    from login import clean_email

    from instance_api import accounts

    def go():
        with state.engine.begin() as c:
            if not accounts.invite_admin(c, clean_email(a.email), a.name.strip(), a.token_hash):
                raise NotAllowed("Lệnh này đã dùng rồi")
            audit(c, a.by, "admin.invited", email=a.email)

    try:
        await asyncio.to_thread(go)
    except ValueError as e:
        raise NotAllowed(str(e)) from e
    return {"hours": accounts.LINK_HOURS}


async def _files(state, a: NoArgs, request_id: str) -> list[dict]:
    return await asyncio.to_thread(files_state, state.engine)


async def _schedule(state, a: NoArgs, request_id: str) -> Any:
    from engine import clock

    return await asyncio.to_thread(clock.state, state.engine, datetime.now(UTC))


async def _watch(state, a: NoArgs, request_id: str) -> dict:
    return await asyncio.to_thread(watch.look, state, datetime.now(UTC))


async def _rotate(state, a: By, request_id: str) -> dict:
    """Gửi lại gói tin này thì chỉ đổi khóa thêm một lần nữa, không hại gì."""
    from engine import rekey

    return {"resealed": await asyncio.to_thread(rekey.rotate, state.engine, state.box, a.by)}


COMMANDS: dict[str, tuple[type[BaseModel], Callable[..., Awaitable]]] = {
    "trial": (TrialArgs, _trial),
    "config.state": (NoArgs, _config(lambda *_: None)),
    "config.propose": (ProposeArgs, _config(_propose)),
    "config.decide": (DecideArgs, _config(lambda config, engine, a, _: config.decide(engine, a.no, by=a.by, approve=a.approve, note=a.note))),
    "config.holidays": (HolidaysArgs, _config(lambda config, engine, a, key: config.set_holidays(engine, a.days, by=a.by, reason=a.reason, base=a.base, request_id=key))),
    "files.state": (NoArgs, _files),
    "upload.link": (LinkArgs, _link),
    "admin.invite": (InviteArgs, _invite),
    "schedule.state": (NoArgs, _schedule),
    "watch.state": (NoArgs, _watch),
    "key.rotate": (By, _rotate),
}
