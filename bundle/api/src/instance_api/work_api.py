"""Làm việc trên trang của doanh nghiệp: gửi biểu mẫu, việc của tôi, hộp duyệt, trang hồ sơ, ủy quyền duyệt."""
import uuid
from datetime import UTC, date, datetime
from typing import Any, Literal

import sqlalchemy as sa
from adapters import SourceDown
from engine import actions, people, work
from engine.errors import NotAllowed
from engine.releases import NoRelease, current
from engine.sources import ViewSources
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field

from instance_api.accounts import Person
from instance_api.commands import _desk
from instance_api.web import SignedIn, check_origin

MAX_DATA = 200  # dòng trong một biểu mẫu


class Said(APIRoute):
    """Bộ máy từ chối thì câu trả lời là lời của nó, viết cho người dùng đọc."""

    def get_route_handler(self):
        handle = super().get_route_handler()

        async def run(request: Request):
            try:
                return await handle(request)
            except (NotAllowed, NoRelease) as e:
                raise HTTPException(409, str(e)) from e
            except SourceDown as e:
                raise HTTPException(503, "Chưa đọc được phần mềm nguồn, hãy thử lại sau ít phút") from e

        return run


router = APIRouter(prefix="/api", route_class=Said, dependencies=[Depends(check_origin)])


class Start(BaseModel):
    request_id: uuid.UUID  # một lần mở biểu mẫu là một mã: bấm hai lần vẫn là một hồ sơ
    org_unit_id: str = Field(max_length=60)
    data: dict[str, Any] = Field(max_length=50)


class Write(BaseModel):
    request_id: uuid.UUID
    data: dict[str, Any] = Field(max_length=50)


class Preview(BaseModel):
    org_unit_id: str = Field(max_length=60)
    data: dict[str, Any] = Field(max_length=50)


class Done(BaseModel):
    data: dict[str, Any] = Field(max_length=50)


class Decision(BaseModel):
    decision: Literal["approved", "rejected", "returned"]
    reason: str | None = Field(None, max_length=1000)


class Reason(BaseModel):
    reason: str = Field(max_length=1000)


class Resolve(Reason):
    action: Literal["retry", "skip", "cancel"]
    data: dict[str, Any] = Field(default_factory=dict, max_length=50)
    source_checked: bool = False


class Delegate(BaseModel):
    to_user: str = Field(max_length=60)
    role_id: str = Field(max_length=60)
    org_unit_id: str = Field(max_length=60)
    first_day: date
    last_day: date


class Started(BaseModel):
    run_id: str


def _sources(request: Request, person: Person) -> ViewSources:
    return ViewSources(request.app.state.engine, person.trial, request.app.state.connections.adapter)


def _check_size(data: dict) -> None:
    if any(isinstance(v, str) and len(v) > 5000 or isinstance(v, (list, dict)) and len(v) > MAX_DATA for v in data.values()):
        raise HTTPException(422, "Nội dung quá dài")


# ---- gửi biểu mẫu


@router.post("/views/{view_id}/methods/{method}")
async def start(view_id: str, method: str, body: Start, person: SignedIn, request: Request) -> Started:
    _check_size(body.data)
    engine = request.app.state.engine
    workflow_id = await _run(actions.workflow_of, engine, person.id, view_id, method)
    if why := await _run(lambda: actions.why_not(current(engine).program, _sources(request, person), workflow_id, person.id)):
        raise HTTPException(409, why)
    desk = await _desk(request.app.state)
    return Started(run_id=await desk.start(workflow_id, person.id, body.org_unit_id, body.data, f"{person.id}:{body.request_id}"))


@router.post("/views/{view_id}/methods/{method}/write", status_code=204)
def write(view_id: str, method: str, body: Write, person: SignedIn, request: Request) -> None:
    """Nút ghi thẳng vào phần mềm nguồn, không qua luồng. Máy chủ tự tra nút này gọi tool nào."""
    _check_size(body.data)
    actions.write(request.app.state.engine, _sources(request, person), person.id, view_id, method, body.data, str(body.request_id))


@router.post("/views/{view_id}/methods/{method}/preview")
def preview(view_id: str, method: str, body: Preview, person: SignedIn, request: Request) -> dict:
    _check_size(body.data)
    engine = request.app.state.engine
    workflow_id = actions.workflow_of(engine, person.id, view_id, method)
    if body.org_unit_id not in current(engine).program.doc["org_units"]:
        raise HTTPException(422, "Không có đơn vị này")
    return actions.preview(engine, _sources(request, person), person.id, workflow_id, body.org_unit_id, body.data)


@router.get("/pick/{key}")
def pick(key: str, person: SignedIn, request: Request, q: str = "") -> list[dict]:
    """Tra danh mục cho ô chọn. Ai lập hay xử lý được một hồ sơ có ô này thì tra được."""
    engine = request.app.state.engine
    if key not in work.PICKS or len(q) > 100:
        raise HTTPException(404, "Không có danh mục này")
    program = current(engine).program
    with engine.connect() as c:
        roles = work.held_roles(c, person.id)
        reads = key == "customer_id" and any(m["type"] == "crm" and people.readers(c, program, person.id, "crm.find_customer", i) for i, m in program.doc["module_instances"].items())
    if not reads and not any(roles & people.starters(program, w) or roles & {s.get("role_id") for s in flow["steps"].values()} for w, flow in program.workflows.items()):
        raise HTTPException(403, "Bạn không có quyền xem danh mục này")
    return work.find(program, _sources(request, person), key, q=q)


# ---- việc của tôi, hộp duyệt, hồ sơ


@router.get("/work")
def inbox(person: SignedIn, request: Request) -> dict:
    return work.inbox(request.app.state.engine, _sources(request, person), person.id)


@router.get("/work/counts")
def counts(person: SignedIn, request: Request) -> dict[str, int]:
    try:
        return work.counts(request.app.state.engine, person.id)
    except NoRelease:
        return {"tasks": 0, "approvals": 0, "notices": 0}


@router.post("/work/notices/read", status_code=204)
def read_notices(person: SignedIn, request: Request) -> None:
    work.read_notices(request.app.state.engine, person.id)


@router.get("/runs/{run_id}")
def run_page(run_id: uuid.UUID, person: SignedIn, request: Request) -> dict:
    if (page := work.run_page(request.app.state.engine, _sources(request, person), person.id, str(run_id))) is None:
        raise HTTPException(404, "Không có hồ sơ này, hoặc bạn không được xem")
    return page


async def _visible(run_id: uuid.UUID, person: Person, request: Request) -> str:
    """Người ngoài cuộc không biết được hồ sơ có tồn tại hay không."""
    engine = request.app.state.engine

    def go() -> bool:
        with engine.connect() as c:
            run = c.execute(sa.text("SELECT * FROM runtime.workflow_run WHERE id = :r"), {"r": run_id}).mappings().first()
            return run is not None and work.may_see(c, current(engine).program, person.id, run)

    if not await _run(go):
        raise HTTPException(404, "Không có hồ sơ này, hoặc bạn không được xem")
    return str(run_id)


@router.post("/runs/{run_id}/cancel", status_code=204)
async def cancel(run_id: uuid.UUID, body: Reason, person: SignedIn, request: Request) -> None:
    await (await _desk(request.app.state)).cancel(await _visible(run_id, person, request), person.id, body.reason)


@router.post("/runs/{run_id}/resolve", status_code=204)
async def resolve(run_id: uuid.UUID, body: Resolve, person: SignedIn, request: Request) -> None:
    _check_size(body.data)
    run = await _visible(run_id, person, request)
    await (await _desk(request.app.state)).resolve(run, person.id, body.action, body.reason, body.data, body.source_checked)


@router.post("/runs/{run_id}/pretend", status_code=204)
async def pretend(run_id: uuid.UUID, person: SignedIn, request: Request) -> None:
    """Hồ sơ của tài khoản thử không có phần mềm nào báo tin, nên người tập bấm thay."""
    run, engine = await _visible(run_id, person, request), request.app.state.engine

    def waiting() -> list:
        with engine.connect() as c:
            if people.world_of_run(c, run) != "sample":
                raise NotAllowed("Chỉ giả lập được ở hồ sơ của tài khoản thử")
            return list(c.execute(sa.text("SELECT id, name, module_instance_id, match FROM runtime.event_wait WHERE run_id = :r AND event_id IS NULL AND seen_at IS NULL"), {"r": run}).mappings())

    todo = await _run(waiting)
    if not todo:
        raise NotAllowed("Hồ sơ này không chờ tin nào")
    desk = await _desk(request.app.state)
    for w in todo:
        await desk.receive_event(f"thử:{w['id']}", w["name"], w["module_instance_id"], w["match"], datetime.now(UTC))


@router.post("/tasks/{task_id}", status_code=204)
async def complete(task_id: uuid.UUID, body: Done, person: SignedIn, request: Request) -> None:
    _check_size(body.data)
    await (await _desk(request.app.state)).complete_task(str(task_id), person.id, body.data)


@router.post("/approvals/{approval_id}", status_code=204)
async def decide(approval_id: uuid.UUID, body: Decision, person: SignedIn, request: Request) -> None:
    await (await _desk(request.app.state)).decide(str(approval_id), person.id, body.decision, body.reason)


# ---- ủy quyền


@router.get("/delegations")
def delegations(person: SignedIn, request: Request) -> dict:
    return actions.delegations(request.app.state.engine, person.id)


@router.post("/delegations", status_code=204)
def delegate(body: Delegate, person: SignedIn, request: Request) -> None:
    actions.delegate(request.app.state.engine, person.id, body.to_user, body.role_id, body.org_unit_id, body.first_day, body.last_day)


@router.delete("/delegations/{delegation_id}", status_code=204)
def end(delegation_id: int, person: SignedIn, request: Request) -> None:
    actions.end_delegation(request.app.state.engine, person.id, delegation_id)


async def _run(fn, *args):
    from asyncio import to_thread

    return await to_thread(fn, *args)
