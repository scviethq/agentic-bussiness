"""Màn hình của người đang đăng nhập. Phần này chỉ đọc, các nút đi qua `work_api`."""
import json
from datetime import datetime
from typing import Any

from adapters import SourceDown
from engine import views
from engine.gateway import Denied
from engine.releases import NoRelease
from engine.sources import ViewSources
from fastapi import APIRouter, HTTPException, Request
from modules import ToolRefused
from pydantic import BaseModel, Field

from instance_api.web import SignedIn

router = APIRouter(prefix="/api")


class Filter(BaseModel):
    key: str
    label: str
    type: str
    options: list[str] | None
    value: Any  # giá trị lúc mở màn hình


class Block(BaseModel):
    key: str
    kind: str
    title: str | None
    size: str
    show: dict
    ready: bool


class Method(BaseModel):
    key: str
    label: str
    kind: str  # start: gửi để bắt đầu một hồ sơ. open: mở màn hình khác. export: tải bảng
    block: str | None
    event: str
    confirm: str | None
    params: dict = Field(alias="with")
    target: str | None
    units: list[dict] = []
    cannot: str | None = None
    fields: list[dict] = []


class View(BaseModel):
    label: str
    blocks: list[Block]
    methods: list[Method]
    filters: list[Filter]


class MenuItem(BaseModel):
    view_id: str
    group: str | None
    order: int


class HomeCard(BaseModel):
    view_id: str
    block: str
    size: str


class MenuOut(BaseModel):
    roles: list[str]
    menu: list[MenuItem]
    home: list[HomeCard]
    views: dict[str, View]
    org_units: dict[str, str]
    sample: bool


class BlockOut(BaseModel):
    rows: list[dict]
    more: bool = False
    as_of: datetime | None = None
    sources: list[str] = []
    notes: list[str] = []
    sample: bool
    reason: str | None = None  # vì sao không có số liệu, viết cho người dùng đọc


@router.get("/me/menu")
def menu(person: SignedIn, request: Request) -> MenuOut:
    try:
        engine = request.app.state.engine
        found = views.menu(engine, views.Viewer(person.id, person.trial), ViewSources(engine, person.trial, request.app.state.connections.adapter))
    except NoRelease:
        found = {"roles": [], "menu": [], "home": [], "views": {}, "org_units": {}}
    return MenuOut(**found, sample=person.trial)


@router.get("/views/{view_id}/blocks/{block}")
def block(view_id: str, block: str, person: SignedIn, request: Request, filters: str = "{}") -> BlockOut:
    try:
        given = json.loads(filters) if len(filters) <= 4000 else None
    except ValueError:
        given = None
    if not isinstance(given, dict):
        raise HTTPException(422, "Bộ lọc không hợp lệ")
    engine, viewer = request.app.state.engine, views.Viewer(person.id, person.trial)
    try:
        data = views.read_block(engine, ViewSources(engine, person.trial, request.app.state.connections.adapter), viewer, view_id, block, given)
    except (views.NoSuchView, NoRelease) as e:
        raise HTTPException(404, "Bạn không có màn hình này") from e
    except views.BadFilter as e:
        raise HTTPException(422, str(e)) from e
    except Denied as e:
        raise HTTPException(403, "Bạn không có quyền xem số liệu này") from e
    except ToolRefused as e:
        return BlockOut(rows=[], sample=person.trial, reason=str(e))
    except SourceDown as e:
        raise HTTPException(503, "Chưa đọc được phần mềm nguồn, hãy thử lại sau ít phút") from e
    return BlockOut(rows=data.rows, more=data.more, as_of=data.as_of, sources=data.sources, notes=data.notes, sample=person.trial)
