"""Quản trị của doanh nghiệp thêm người, giao vai trò, nối người với mã của họ ở phần mềm nguồn."""
import unicodedata
from typing import Annotated

import sqlalchemy as sa
from engine.releases import NoRelease, Release, current
from engine.trace import audit
from engine.views import owned_systems
from fastapi import APIRouter, Depends, HTTPException, Request
from login import clean_email
from pydantic import BaseModel, Field, field_validator

from instance_api import accounts
from instance_api.web import Admin, Db, check_origin

router = APIRouter(prefix="/api/people", dependencies=[Depends(check_origin)])


class RoleIn(BaseModel):
    role_id: str = Field(max_length=100)
    org_unit_id: str = Field(max_length=100)


class RolesIn(BaseModel):
    roles: list[RoleIn] = Field(max_length=50)


class PersonIn(RolesIn):
    email: str = Field(max_length=300)
    name: str = Field(max_length=300)
    trial: bool = False
    is_admin: bool = False

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return clean_email(v)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not 1 <= len(v) <= 120 or any(unicodedata.category(ch) in {"Cc", "Cs", "Zl", "Zp"} for ch in v):
            raise ValueError("Tên phải dài từ 1 đến 120 ký tự, không xuống dòng")
        return v


class RightsIn(BaseModel):
    active: bool | None = None
    is_admin: bool | None = None


class SourcesIn(BaseModel):
    sources: dict[Annotated[str, Field(max_length=100)], Annotated[str, Field(max_length=200)]] = Field(max_length=50)


class PersonOut(BaseModel):
    id: str
    name: str
    email: str
    trial: bool
    is_admin: bool
    active: bool
    has_password: bool
    sso: bool  # đã nối với tài khoản công ty
    roles: list[RoleIn]
    sources: dict[str, str]


class Named(BaseModel):
    id: str
    name: str


class Source(Named):
    linked: bool  # đã nối, nên hỏi được danh sách người ở đó


class PeopleOut(BaseModel):
    people: list[PersonOut]
    roles: list[Named]
    org_units: list[Named]
    #: Phần mềm có dữ liệu chia theo từng người, nên cần biết mã của mỗi người ở đó.
    systems: list[Source]


class LinkOut(BaseModel):
    token: str | None  # trang tự ghép với địa chỉ của chính nó. None: người này chỉ vào bằng tài khoản công ty


def _release(request: Request) -> Release:
    try:
        return current(request.app.state.engine)
    except NoRelease as e:
        raise HTTPException(409, "Doanh nghiệp chưa phát hành bản thiết kế nào") from e


def _tree(units: dict) -> list[Named]:
    """Đơn vị theo thứ tự cây, thụt vào theo cấp."""
    out: list[Named] = []

    def walk(parent: str | None, depth: int) -> None:
        for u, x in sorted(((u, x) for u, x in units.items() if x["parent_id"] == parent), key=lambda i: (i[1].get("order", 0), i[1]["name"])):
            out.append(Named(id=u, name=" " * 3 * depth + x["name"]))
            walk(u, depth + 1)

    walk(None, 0)
    return out


def _everyone(c: sa.Connection) -> list[PersonOut]:
    roles, sources = {}, {}
    for r in c.execute(sa.text("SELECT * FROM registry.user_role ORDER BY role_id, org_unit_id")):
        roles.setdefault(r.user_id, []).append(RoleIn(role_id=r.role_id, org_unit_id=r.org_unit_id))
    for r in c.execute(sa.text("SELECT * FROM registry.source_user")):
        sources.setdefault(r.user_id, {})[r.system_id] = r.source_id
    rows = c.execute(sa.text("SELECT u.id, u.name, u.trial, u.active, a.email, a.is_admin, a.password_hash IS NOT NULL AS has_password, "
                             "EXISTS (SELECT 1 FROM registry.sso_link l WHERE l.user_id = a.user_id) AS sso "
                             "FROM registry.account a JOIN registry.app_user u ON u.id = a.user_id ORDER BY u.active DESC, u.name, a.email")).mappings()
    return [PersonOut(**r, roles=roles.get(r["id"], []), sources=sources.get(r["id"], {})) for r in rows]


def _load(c: sa.Connection, user_id: str) -> sa.RowMapping:
    row = c.execute(sa.text("SELECT u.id, u.trial, u.active, a.email, a.is_admin FROM registry.account a JOIN registry.app_user u ON u.id = a.user_id "
                            "WHERE u.id = :u FOR UPDATE"), {"u": user_id}).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Không có người này")
    return row


def _put_roles(c: sa.Connection, release: Release, user_id: str, roles: list[RoleIn]) -> None:
    doc = release.program.doc
    kept = {tuple(r) for r in c.execute(sa.text("SELECT role_id, org_unit_id FROM registry.user_role WHERE user_id = :u"), {"u": user_id})}
    wanted = {(r.role_id, r.org_unit_id) for r in roles}
    for role_id, unit in wanted - kept:  # vai trò cũ mà bản mới đã bỏ thì vẫn cho để yên
        if role_id not in doc["roles"] or unit not in doc["org_units"]:
            raise HTTPException(422, "Vai trò hoặc đơn vị này không có trong bản đang chạy")
    for role_id, unit in kept - wanted:
        c.execute(sa.text("DELETE FROM registry.user_role WHERE user_id = :u AND role_id = :r AND org_unit_id = :o"), {"u": user_id, "r": role_id, "o": unit})
    for role_id, unit in wanted - kept:
        c.execute(sa.text("INSERT INTO registry.user_role (user_id, role_id, org_unit_id) VALUES (:u, :r, :o)"), {"u": user_id, "r": role_id, "o": unit})


@router.get("")
def everyone(admin: Admin, c: Db, request: Request) -> PeopleOut:
    try:
        doc = current(request.app.state.engine).program.doc
    except NoRelease:
        return PeopleOut(people=_everyone(c), roles=[], org_units=[], systems=[])
    linked = set(c.execute(sa.text("SELECT system_id FROM registry.connection")).scalars())
    return PeopleOut(people=_everyone(c), roles=[Named(id=r, name=x["label"]) for r, x in doc["roles"].items() if x.get("enabled", True)],
                     org_units=_tree(doc["org_units"]), systems=[Source(id=s, name=doc["systems"][s]["name"], linked=s in linked) for s in owned_systems(doc)])


@router.post("", status_code=201)
def add_person(body: PersonIn, admin: Admin, c: Db, request: Request) -> LinkOut:
    if body.trial and body.is_admin:
        raise HTTPException(422, "Tài khoản thử không làm quản trị được")
    user_id = accounts.add(c, body.email, body.name, trial=body.trial, is_admin=body.is_admin)
    if user_id is None:
        raise HTTPException(409, "Email này đã có tài khoản")
    if body.roles:
        _put_roles(c, _release(request), user_id, body.roles)
    audit(c, admin.id, "person.added", user_id=user_id, trial=body.trial, is_admin=body.is_admin, roles=[r.model_dump() for r in body.roles])
    return LinkOut(token=accounts.issue_link(c, user_id) if accounts.may_use_password(c, user_id) else None)


@router.post("/{user_id}/link")
def new_link(user_id: str, admin: Admin, c: Db) -> LinkOut:
    if not _load(c, user_id)["active"]:
        raise HTTPException(409, "Tài khoản đang bị khóa, hãy mở khóa trước")
    if not accounts.may_use_password(c, user_id):
        raise HTTPException(409, accounts.SSO_ONLY)
    audit(c, admin.id, "person.link_issued", user_id=user_id)
    return LinkOut(token=accounts.issue_link(c, user_id))


@router.delete("/{user_id}/sso")
def unlink(user_id: str, admin: Admin, c: Db) -> list[PersonOut]:
    """Lần đăng nhập công ty kế tiếp sẽ khớp lại bằng email."""
    _load(c, user_id)
    if c.execute(sa.text("DELETE FROM registry.sso_link WHERE user_id = :u RETURNING 1"), {"u": user_id}).first():
        c.execute(sa.text("DELETE FROM registry.login_session WHERE user_id = :u AND sso"), {"u": user_id})
        audit(c, admin.id, "person.sso_unlinked", user_id=user_id)
    return _everyone(c)


@router.put("/{user_id}/roles")
def set_roles(user_id: str, body: RolesIn, admin: Admin, c: Db, request: Request) -> list[PersonOut]:
    _load(c, user_id)
    _put_roles(c, _release(request), user_id, body.roles)
    audit(c, admin.id, "person.roles_set", user_id=user_id, roles=[r.model_dump() for r in body.roles])
    return _everyone(c)


@router.put("/{user_id}/sources")
def set_sources(user_id: str, body: SourcesIn, admin: Admin, c: Db, request: Request) -> list[PersonOut]:
    """Nối với mã ở phần mềm nguồn. Để trống là bỏ nối."""
    person, doc = _load(c, user_id), _release(request).program.doc
    if person["trial"]:
        raise HTTPException(409, "Tài khoản thử chỉ xem dữ liệu mẫu nên không nối với phần mềm nào")
    if set(body.sources) - set(doc["systems"]):
        raise HTTPException(422, "Phần mềm này không có trong bản đang chạy")
    for system_id, raw in body.sources.items():
        c.execute(sa.text("DELETE FROM registry.source_user WHERE user_id = :u AND system_id = :s"), {"u": user_id, "s": system_id})
        if source_id := raw.strip():
            c.execute(sa.text("INSERT INTO registry.source_user (user_id, system_id, source_id) VALUES (:u, :s, :i)"), {"u": user_id, "s": system_id, "i": source_id})
    audit(c, admin.id, "person.sources_set", user_id=user_id, sources=body.sources)
    return _everyone(c)


@router.patch("/{user_id}")
def set_rights(user_id: str, body: RightsIn, admin: Admin, c: Db) -> list[PersonOut]:
    # Khóa mọi dòng quản trị theo cùng thứ tự: hai quản trị khóa nhau cùng lúc thì chỉ một người làm được.
    admins = c.execute(sa.text("SELECT a.user_id, u.active FROM registry.account a JOIN registry.app_user u ON u.id = a.user_id "
                               "WHERE a.is_admin ORDER BY a.user_id FOR UPDATE")).all()
    person = _load(c, user_id)
    active = person["active"] if body.active is None else body.active
    is_admin = person["is_admin"] if body.is_admin is None else body.is_admin
    if person["trial"] and is_admin:
        raise HTTPException(422, "Tài khoản thử không làm quản trị được")
    if person["is_admin"] and not (active and is_admin) and not any(a.active for a in admins if a.user_id != user_id):
        raise HTTPException(409, "Phải còn ít nhất một quản trị đang hoạt động")
    if not active:
        accounts.lock_out(c, user_id)
    else:
        c.execute(sa.text("UPDATE registry.app_user SET active = true WHERE id = :u"), {"u": user_id})
    if is_admin != person["is_admin"]:
        c.execute(sa.text("UPDATE registry.account SET is_admin = :a WHERE user_id = :u"), {"a": is_admin, "u": user_id})
        c.execute(sa.text("DELETE FROM registry.login_session WHERE user_id = :u"), {"u": user_id})  # đăng nhập lại để qua bước hai
    audit(c, admin.id, "person.rights_set", user_id=user_id, active=active, is_admin=is_admin)
    return _everyone(c)
