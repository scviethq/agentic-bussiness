"""Nhận file Excel, CSV thẳng từ trình duyệt của người nạp.

Studio chỉ xin đường dẫn; nó không thấy file. Token nằm sau dấu # của đường dẫn nên không vào log nào. File gốc đọc xong
là bỏ: chỉ giữ các dòng đã đổi sang tên chuẩn, và câu báo lỗi không nhắc lại nội dung ô.
"""
import asyncio
import hashlib
import json
import uuid
from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Any
from urllib.parse import unquote

import sqlalchemy as sa
from core.catalog import load_catalog
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel

LINK_MINUTES = 15
KEEP = 3  # số lần nạp gần nhất còn giữ, kể cả lần đang dùng
SHOWN = 5
EXPIRED = "Đường dẫn này đã hết hạn hoặc đã dùng rồi. Hãy lấy đường dẫn mới trong Studio"

router = APIRouter(prefix="/api/uploads")
_one_file = asyncio.Lock()  # đọc file tốn bộ nhớ nên lần lượt từng cái


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ---- lệnh từ Studio


def _file_feeds(engine: sa.Engine) -> dict[tuple[str, str], dict]:
    """(hệ thống, loại dữ liệu) nào lấy từ file, theo bản phát hành đang chạy."""
    from engine.releases import current

    doc, catalog, out = current(engine).program.doc, load_catalog(), {}
    allowed = catalog.adapters["spreadsheet"]["entities"]
    for module in doc["module_instances"].values():
        for entity, feed in module.get("data", {}).items():
            system_id = feed.get("system_id", module["system_id"])
            system = doc["systems"][system_id]
            if system.get("connection", {}).get("platform") == "spreadsheet" and entity in allowed:
                out.setdefault((system_id, entity), {"system": system["name"], "every": feed.get("every")})
    return out


def make_link(engine: sa.Engine, system_id: str, entity: str, token_hash: str, by: str) -> dict:
    from engine.errors import NotAllowed

    if (system_id, entity) not in _file_feeds(engine):
        raise NotAllowed("Loại dữ liệu này không lấy từ file, theo bản phát hành đang chạy")
    with engine.begin() as c:
        c.execute(sa.text("DELETE FROM registry.upload_link WHERE expires_at < now() - interval '1 day'"))
        until = c.execute(sa.text("INSERT INTO registry.upload_link (token_hash, system_id, entity, made_by, expires_at) "
                                  "VALUES (:h, :s, :e, :b, now() + make_interval(mins => :m)) ON CONFLICT DO NOTHING RETURNING expires_at"),
                          {"h": token_hash, "s": system_id, "e": entity, "b": by, "m": LINK_MINUTES}).scalar()
    if until is None:
        raise NotAllowed("Lệnh này đã dùng rồi")
    return {"expires_at": until}


def files_state(engine: sa.Engine) -> list[dict]:
    entities = load_catalog().entities
    with engine.connect() as c:
        loads = c.execute(sa.text("SELECT * FROM mirror.load WHERE status <> 'checked' ORDER BY loaded_at DESC")).mappings().all()
    return [{"system_id": s, "system": feed["system"], "entity": e, "label": entities[e]["label"], "every": feed["every"],
             "loads": [{"rows": x["rows"], "loaded_by": x["loaded_by"], "loaded_at": x["loaded_at"], "current": x["status"] == "current",
                        "totals": _totals(e, x["totals"], None)} for x in loads if (x["system_id"], x["entity"]) == (s, e)]}
            for (s, e), feed in _file_feeds(engine).items()]


def _totals(entity: str, now: dict, before: dict | None) -> list[dict]:
    fields = load_catalog().entities[entity]["fields"]
    return [{"label": fields[f].get("label", f), "value": v, "before": (before or {}).get(f)} for f, v in now.items() if f in fields]


# ---- trang nạp file


class Link(BaseModel):
    token_hash: str
    system_id: str
    entity: str
    made_by: str


def upload_link(request: Request, x_upload_token: Annotated[str, Header()] = "") -> Link:
    """Hết hạn, đã dùng hay bịa ra thì cùng một câu trả lời."""
    with request.app.state.engine.connect() as c:
        row = c.execute(sa.text("SELECT * FROM registry.upload_link WHERE token_hash = :h AND used_at IS NULL AND expires_at > now()"),
                        {"h": _hash(x_upload_token)}).mappings().first()
    if row is None:
        raise HTTPException(403, EXPIRED)
    return Link(**{k: row[k] for k in Link.model_fields})


Opened = Annotated[Link, Depends(upload_link)]


def _previous(c: sa.Connection, link: Link) -> sa.RowMapping | None:
    return c.execute(sa.text("SELECT * FROM mirror.load WHERE system_id = :s AND entity = :e AND status = 'current'"),
                     {"s": link.system_id, "e": link.entity}).mappings().first()


def _seen(row: sa.RowMapping | None) -> dict | None:
    return row and {"rows": row["rows"], "loaded_at": row["loaded_at"]}


@router.get("/target")
def target(link: Opened, request: Request) -> dict:
    state, entity = request.app.state, load_catalog().entities[link.entity]
    feed = _file_feeds(state.engine).get((link.system_id, link.entity))
    if feed is None:
        raise HTTPException(409, "Bản phát hành đang chạy không còn lấy loại dữ liệu này từ file")
    with state.engine.connect() as c:
        previous = _seen(_previous(c, link))
    return {"business": state.settings.business_name, "system": feed["system"], "label": entity["label"], "previous": previous,
            "fields": [{"name": f, "label": x.get("label", f), "type": x["type"], "required": x.get("required", False)} for f, x in entity["fields"].items()]}


async def _body(request: Request, limit: int) -> bytes:
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > limit:
            break  # phần đọc file sẽ nói là quá lớn
    return bytes(data)


@router.post("/check")
async def check(link: Opened, request: Request, x_file_name: Annotated[str, Header()] = "", x_mapping: Annotated[str | None, Header()] = None) -> dict:
    """Đọc thử file và giữ tạm. Số đang dùng chưa đổi cho tới khi người nạp bấm nhận."""
    from adapters.spreadsheet import MAX_BYTES, BadFile

    try:
        mapping = None if x_mapping is None else json.loads(unquote(x_mapping))
        if mapping is not None and not (isinstance(mapping, dict) and all(isinstance(v, str) for v in mapping.values())):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "Cách ghép cột gửi lên không đúng dạng") from None
    async with _one_file:
        data = await _body(request, MAX_BYTES + 1)
        try:
            return await asyncio.to_thread(_check, request.app.state.engine, link, unquote(x_file_name), data, mapping)
        except BadFile as e:
            raise HTTPException(422, str(e)) from None


def _check(engine: sa.Engine, link: Link, name: str, data: bytes, mapping: dict | None) -> dict:
    from adapters.spreadsheet import BadFile, Converted, convert, guess, read_file

    fields, table = load_catalog().entities[link.entity]["fields"], read_file(name, data)
    with engine.connect() as c:
        previous = _previous(c, link)
    if mapping is None:
        mapping = guess(table.columns, fields, previous and previous["mapping"])
    problem, got = None, Converted([])
    try:
        got = convert(table, mapping, fields)
    except BadFile as e:  # chọn cột chưa xong: trang vẫn hiện các cột để chọn tiếp
        problem = str(e)
    kinds = "money" if any(fields[f]["type"] == "money" for f in mapping if f in fields) else "number"
    totals = {f: _tidy(sum(r[f] or 0 for r in got.rows)) for f in mapping if f in fields and fields[f]["type"] == kinds} if got.rows else {}
    return {"sheet": table.sheet, "columns": table.columns, "mapping": mapping, "problem": problem, "rows": len(table.rows),
            "errors": [asdict(e) for e in got.errors], "error_count": got.error_count, "sample": got.rows[:SHOWN],
            "totals": _totals(link.entity, totals, previous and previous["totals"]), "previous": _seen(previous),
            "load_id": _keep(engine, link, got.rows, totals, mapping) if got.rows else None}


def _tidy(total: Any) -> Any:
    return round(total, 4) if isinstance(total, float) else total


def _keep(engine: sa.Engine, link: Link, rows: list[dict], totals: dict, mapping: dict) -> str:
    load_id = str(uuid.uuid4())
    with engine.begin() as c:
        # Mỗi đường dẫn chỉ giữ lần đọc thử cuối; lần đọc thử bỏ dở của người khác thì dọn sau một giờ.
        c.execute(sa.text("DELETE FROM mirror.load WHERE status = 'checked' AND (link = :h OR checked_at < now() - interval '1 hour')"), {"h": link.token_hash})
        c.execute(sa.text("INSERT INTO mirror.load (id, system_id, entity, status, rows, totals, mapping, loaded_by, link) "
                          "VALUES (:i, :s, :e, 'checked', :n, CAST(:t AS jsonb), CAST(:m AS jsonb), :b, :h)"),
                  {"i": load_id, "s": link.system_id, "e": link.entity, "n": len(rows), "t": json.dumps(totals), "b": link.made_by,
                   "m": json.dumps(mapping, ensure_ascii=False), "h": link.token_hash})
        # Một câu lệnh cho cả nghìn dòng: 50.000 câu lẻ thì quá chậm.
        for i in range(0, len(rows), 1000):
            c.execute(sa.text("INSERT INTO mirror.row (load_id, data) SELECT :i, x FROM jsonb_array_elements(CAST(:d AS jsonb)) x"),
                      {"i": load_id, "d": json.dumps(rows[i:i + 1000], ensure_ascii=False)})
    return load_id


class AcceptIn(BaseModel):
    load_id: uuid.UUID


class AcceptOut(BaseModel):
    rows: int
    loaded_at: datetime


@router.post("/accept")
def accept(link: Opened, body: AcceptIn, request: Request) -> AcceptOut:
    from engine import trace

    place = {"s": link.system_id, "e": link.entity}
    with request.app.state.engine.begin() as c:
        c.execute(sa.text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"load:{link.system_id}:{link.entity}"})
        if not c.execute(sa.text("UPDATE registry.upload_link SET used_at = now() WHERE token_hash = :h AND used_at IS NULL RETURNING 1"), {"h": link.token_hash}).first():
            raise HTTPException(403, EXPIRED)
        if not c.execute(sa.text("SELECT 1 FROM mirror.load WHERE id = :i AND link = :h AND status = 'checked' FOR UPDATE"), {"i": body.load_id, "h": link.token_hash}).first():
            raise HTTPException(409, "Lần đọc file này không còn nữa, hãy chọn lại file")
        c.execute(sa.text("UPDATE mirror.load SET status = 'old' WHERE system_id = :s AND entity = :e AND status = 'current'"), place)
        row = c.execute(sa.text("UPDATE mirror.load SET status = 'current', loaded_at = clock_timestamp() WHERE id = :i RETURNING rows, totals, loaded_at"),
                        {"i": body.load_id}).one()
        c.execute(sa.text("DELETE FROM mirror.load WHERE id IN (SELECT id FROM mirror.load WHERE system_id = :s AND entity = :e AND status <> 'checked' "
                          "ORDER BY loaded_at DESC OFFSET :k)"), {**place, "k": KEEP})
        trace.audit(c, link.made_by, "file.loaded", system_id=link.system_id, entity=link.entity, rows=row.rows)
    return AcceptOut(rows=row.rows, loaded_at=row.loaded_at)
