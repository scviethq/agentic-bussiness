"""Nhận lệnh đã ký từ trung tâm. Hiện chỉ có một lệnh: chạy thử một đơn."""
import asyncio
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, ValidationError
from release_signing import InvalidReleaseSignature, SignedRelease, verify

from instance_api.identity import engine_state
from instance_api.settings import Settings

VALID_FOR = timedelta(minutes=5)
CONNECT_SECONDS = 5

router = APIRouter()


class TrialArgs(BaseModel):
    workflow_id: str
    values: dict[str, bool | int | float]


class CommandPayload(BaseModel):
    """Bản phát hành cũng ký bằng khóa này nhưng không có trường `command`, nên không dùng lẫn được."""

    command: Literal["trial"]
    instance_id: str
    issued_at: AwareDatetime
    args: TrialArgs


class LineOut(BaseModel):
    at: datetime
    step: str | None
    text: str


class TrialOut(BaseModel):
    status: str
    lines: list[LineOut]


async def connect(settings: Settings):
    from temporalio.client import Client

    return await asyncio.wait_for(Client.connect(settings.temporal_address), CONNECT_SECONDS)


@router.post("/internal/command")
async def receive_command(body: SignedRelease, request: Request) -> TrialOut:
    state, settings = request.app.state, request.app.state.settings
    try:
        verify(body, settings.release_public_keys)
    except InvalidReleaseSignature as e:
        raise HTTPException(401, f"Chữ ký của lệnh không hợp lệ: {e}") from e
    if body.payload.get("instance_id") != settings.instance_id:
        raise HTTPException(403, "Lệnh này dành cho bản chạy khác")
    try:
        command = CommandPayload.model_validate(body.payload)
    except ValidationError as e:
        raise HTTPException(422, "Nội dung lệnh thiếu hoặc sai trường") from e
    if abs(datetime.now(command.issued_at.tzinfo) - command.issued_at) > VALID_FOR:
        raise HTTPException(403, "Lệnh đã quá 5 phút, hoặc đồng hồ của server bị lệch")
    if await asyncio.to_thread(engine_state, state.engine, settings.bundle_version) != "ok":
        raise HTTPException(503, "Bộ máy chạy luồng chưa lên, hãy thử lại sau ít phút")
    return await _trial(state, command.args, request_id=body.signature)


async def _trial(state, args: TrialArgs, request_id: str) -> TrialOut:
    # Chỉ nạp khi có lệnh đầu tiên: phần lớn thời gian api không cần tới bộ máy.
    from adapters.fake import FakeSources
    from engine import trial
    from engine.desk import Desk, NotAllowed

    try:
        if getattr(state, "temporal", None) is None:
            state.temporal = await connect(state.settings)
    except (RuntimeError, TimeoutError) as e:
        raise HTTPException(503, "Chưa nối được bộ máy chạy luồng, hãy thử lại sau ít phút") from e
    sources = FakeSources(state.settings.database_url)
    try:
        result = await trial.run(state.engine, Desk(state.engine, state.temporal), sources, args.workflow_id, args.values, request_id=request_id)
    except NotAllowed as e:
        raise HTTPException(409, str(e)) from e
    finally:
        sources.close()
    return TrialOut(status=result.status, lines=[LineOut(at=x.at, step=x.step, text=x.text) for x in result.lines])
