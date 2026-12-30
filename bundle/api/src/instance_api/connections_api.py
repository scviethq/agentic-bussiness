"""Trang Kết nối, chỉ cho quản trị của doanh nghiệp. Khóa chỉ đi vào, không bao giờ đi ra."""
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

import sqlalchemy as sa
from adapters import SourceDown, SourceRefused
from adapters.odoo import Login
from adapters.outbound import private_allowed
from core.catalog import load_catalog
from engine import connections
from engine.releases import NoRelease, current
from engine.trace import audit
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from instance_api.web import Admin, check_origin

router = APIRouter(prefix="/api/connections", dependencies=[Depends(check_origin)])


class ConnectionIn(BaseModel):
    url: str = Field(max_length=300)
    database: str = Field(max_length=200)
    login: str = Field(max_length=300)
    key: str | None = Field(None, max_length=500)  # trống: giữ khóa cũ, chỉ khi ba ô trên không đổi

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip()
        try:
            parts = urlsplit(v if "//" in v else f"https://{v}")
            port = parts.port
        except ValueError:
            raise ValueError("Địa chỉ không đúng") from None
        if parts.scheme != "https" and not (parts.scheme == "http" and private_allowed()):
            raise ValueError("Địa chỉ phải bắt đầu bằng https://")
        if not parts.hostname or parts.username is not None or "@" in parts.netloc:
            raise ValueError("Địa chỉ không đúng")
        host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
        return f"{parts.scheme}://{host}" + (f":{port}" if port else "")  # người ta hay chép cả /odoo hay /web phía sau

    @field_validator("database", "login")
    @classmethod
    def _filled(cls, v: str) -> str:
        v = v.strip()
        if not v or any(ord(ch) < 32 for ch in v):
            raise ValueError("Còn ô chưa điền")
        return v


class ItemOut(BaseModel):
    label: str
    reason: str | None
    missing: list[str]


class CheckOut(BaseModel):
    at: datetime
    version: int | None
    reason: str | None
    can_write: bool
    items: list[ItemOut]


class ConnectionOut(BaseModel):
    system_id: str
    name: str
    platform: str
    #: odoo: nối được ở đây. file: nạp file trên Studio. later: chưa làm.
    way: Literal["odoo", "file", "later"]
    holds: list[str]
    url: str | None = None
    database: str | None = None
    login: str | None = None
    key_set_at: datetime | None = None
    key_lost: bool = False  # có dòng mà khóa không mở được nữa
    check: CheckOut | None = None
    write_on: bool = False  # cho phép ghi; đổi địa chỉ hay khóa thì tự tắt
    can_hold_orders: bool = False  # phần mềm này giữ đơn bán, thứ duy nhất ghi được ở bản này


class SourcePerson(BaseModel):
    id: str
    name: str
    email: str


def _doc(request: Request) -> dict:
    try:
        return current(request.app.state.engine).program.doc
    except NoRelease as e:
        raise HTTPException(409, "Doanh nghiệp chưa phát hành bản thiết kế nào") from e


def _platform(system: dict) -> str:
    return system.get("connection", {}).get("platform", "")


def _odoo_only(request: Request, system_id: str) -> None:
    system = _doc(request)["systems"].get(system_id)
    if system is None:
        raise HTTPException(404, "Không có phần mềm này trong bản đang chạy")
    if _platform(system) != "odoo":
        raise HTTPException(409, "Bản này mới nối được Odoo")


def _all(request: Request) -> list[ConnectionOut]:
    doc, catalog, state, out = _doc(request), load_catalog(), request.app.state, []
    label = lambda e: catalog.entities[e]["label"] if e in catalog.entities else e
    field = lambda e, f: catalog.entities[e]["fields"].get(f, {}).get("label", f) if e in catalog.entities else f
    with state.engine.connect() as c:
        for system_id, system in sorted(doc["systems"].items(), key=lambda i: i[1]["no"]):
            platform = _platform(system)
            one = ConnectionOut(system_id=system_id, name=system["name"], platform=catalog.adapters.get(platform, {}).get("name", platform),
                                way={"odoo": "odoo", "spreadsheet": "file"}.get(platform, "later"), holds=[label(e) for e in connections.holds(doc, system_id)])
            if one.way == "odoo" and (saved := connections.load(c, state.box, system_id)):
                r, f = saved.row, saved.row["findings"]
                one = one.model_copy(update={"url": r["url"], "database": r["database"], "login": r["login"], "key_set_at": r["key_set_at"], "key_lost": saved.login is None, "write_on": r["write_on_at"] is not None, "can_hold_orders": "order" in connections.holds(doc, system_id),
                                             "check": f and CheckOut(at=r["checked_at"], version=f["version"], reason=f["reason"], can_write=f["can_write"], items=[
                                                 ItemOut(label=label(i["entity"]), reason=i["reason"], missing=[field(i["entity"], m) for m in i["missing"]]) for i in f["items"]])})
            out.append(one)
    return out


@router.get("")
def everything(admin: Admin, request: Request) -> list[ConnectionOut]:
    return _all(request)


@router.put("/{system_id}")
def save(system_id: str, body: ConnectionIn, admin: Admin, request: Request) -> list[ConnectionOut]:
    """Lưu rồi thử luôn. Kết quả thử nằm trong câu trả lời, kể cả khi không nối được."""
    _odoo_only(request, system_id)
    state, key = request.app.state, (body.key or "").strip()
    with state.engine.begin() as c:
        c.execute(sa.text("SELECT pg_advisory_xact_lock(hashtextextended(:s, 0))"), {"s": f"connection:{system_id}"})
        old = connections.load(c, state.box, system_id)
        if not key:
            same = old and old.login and (old.login.url, old.login.database, old.login.user) == (body.url, body.database, body.login)
            if not same:
                raise HTTPException(422, "Hãy nhập khóa API. Đổi địa chỉ, database hay tên đăng nhập thì phải nhập lại khóa")
            key = old.login.key
        connections.save(c, state.box, system_id, Login(body.url, body.database, body.login, key))
        audit(c, admin.id, "connection.saved", system_id=system_id, url=body.url, database=body.database, login=body.login, new_key=bool(body.key))
    state.connections.check(system_id)
    return _all(request)


@router.post("/{system_id}/check")
def check(system_id: str, admin: Admin, request: Request) -> list[ConnectionOut]:
    _odoo_only(request, system_id)
    try:
        request.app.state.connections.check(system_id)
    except KeyError:
        raise HTTPException(409, "Chưa có khóa để thử, hãy nhập khóa API") from None
    return _all(request)


class WriteIn(BaseModel):
    on: bool


@router.post("/{system_id}/write")
def allow_writing(system_id: str, body: WriteIn, admin: Admin, request: Request) -> list[ConnectionOut]:
    _odoo_only(request, system_id)
    if why := request.app.state.connections.allow_writing(system_id, admin.id, body.on):
        raise HTTPException(409, why)
    return _all(request)


@router.delete("/{system_id}")
def remove(system_id: str, admin: Admin, request: Request) -> list[ConnectionOut]:
    with request.app.state.engine.begin() as c:
        if c.execute(sa.text("DELETE FROM registry.connection WHERE system_id = :s RETURNING 1"), {"s": system_id}).first():
            audit(c, admin.id, "connection.removed", system_id=system_id)
    return _all(request)


@router.get("/{system_id}/people")
def people(system_id: str, admin: Admin, request: Request) -> list[SourcePerson]:
    """Người dùng ở phần mềm đó, để quản trị chọn thay vì gõ mã."""
    _odoo_only(request, system_id)
    odoo = request.app.state.connections.odoo(system_id)
    if odoo is None:
        raise HTTPException(409, "Chưa nối phần mềm này")
    try:
        return [SourcePerson(**p) for p in odoo.people()]
    except SourceRefused as e:
        raise HTTPException(409, str(e)) from e
    except SourceDown as e:
        raise HTTPException(503, "Chưa đọc được danh sách người dùng, hãy thử lại sau ít phút") from e
