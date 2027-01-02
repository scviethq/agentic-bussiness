"""Phần mềm nguồn giả, để thử bộ máy khi chưa có phần mềm thật.

Cư xử như một phần mềm ngoài: kết nối riêng, ghi là xong ngay, và KHÔNG tự chống trùng. Đặt được sự cố trước, kể cả
"đã ghi rồi mới mất kết nối". Sự cố nằm trong CSDL nên tiến trình khác cũng gặp.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator, Mapping

import sqlalchemy as sa

from .base import ResultUnknown, SourceDown, SourceRefused, equals, narrow

IDS = {"order": ("order_id", "DH"), "einvoice": ("invoice_no", "HD"), "reservation": ("id", "GH")}
TABLES = """
CREATE SCHEMA IF NOT EXISTS fake_source;
CREATE TABLE IF NOT EXISTS fake_source.record (
    n bigserial PRIMARY KEY, system_id text NOT NULL, entity text NOT NULL, data jsonb NOT NULL, key text, by text,
    cancelled boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS fake_source.fault (
    id bigserial PRIMARY KEY, system_id text NOT NULL, entity text NOT NULL, op text NOT NULL, at text NOT NULL,
    kind text NOT NULL, left_times integer NOT NULL
);
"""
HOLD_SECONDS = 60


class FakeAdapter:
    def __init__(self, url: str | sa.Engine, system_id: str, can_find_by_key: bool = True):
        self._db = sa.create_engine(url, isolation_level="AUTOCOMMIT", pool_pre_ping=True) if isinstance(url, str) else url
        self.system_id, self.can_find_by_key = system_id, can_find_by_key

    def close(self) -> None:
        self._db.dispose()

    def _run(self, sql: str, **params) -> sa.CursorResult:
        with self._db.connect() as c:
            r = c.execute(sa.text(sql), {"s": self.system_id, **params})
            return r.freeze()() if r.returns_rows else r

    # ---- chuẩn bị cho một lần thử

    def prepare(self) -> None:
        self._run(TABLES)

    def seed(self, entity: str, rows: list[dict]) -> None:
        for row in rows:
            self._run("INSERT INTO fake_source.record (system_id, entity, data) VALUES (:s, :e, CAST(:d AS jsonb))",
                      e=entity, d=json.dumps(row, ensure_ascii=False))

    def fail(self, entity: str, op: str, when: str, kind: str, times: int = 1) -> None:
        """when: before, after. kind: down (chưa ghi), unknown (mất câu trả lời), hold (đứng im 60 giây)."""
        self._run("INSERT INTO fake_source.fault (system_id, entity, op, at, kind, left_times) VALUES (:s, :e, :o, :w, :k, :t)",
                  e=entity, o=op, w=when, k=kind, t=times)

    def _fault(self, entity: str, op: str, when: str) -> None:
        kind = self._run("UPDATE fake_source.fault SET left_times = left_times - 1 WHERE id = (SELECT id FROM fake_source.fault "
                         "WHERE system_id = :s AND entity = :e AND op = :o AND at = :w AND left_times > 0 ORDER BY id LIMIT 1 FOR UPDATE) "
                         "RETURNING kind", e=entity, o=op, w=when).scalar_one_or_none()
        if kind == "down":
            raise SourceDown("Phần mềm nguồn đang ngừng")
        if kind == "unknown":
            raise ResultUnknown("Mất kết nối trước khi nhận được câu trả lời")
        if kind == "hold":
            time.sleep(HOLD_SECONDS)

    # ---- giao diện Adapter

    def read(self, entity: str, **where) -> list[dict]:
        self._fault(entity, "read", "before")
        match = json.dumps(equals(where), ensure_ascii=False)
        rows = self._run("SELECT data FROM fake_source.record WHERE system_id = :s AND entity = :e AND data @> CAST(:m AS jsonb) "
                         "AND (NOT cancelled OR entity = 'order') ORDER BY n", e=entity, m=match).scalars().all()
        return [self._figures(entity, r) for r in narrow(rows, where)]

    def _figures(self, entity: str, row: dict) -> dict:
        """Những số mà phần mềm thật tự tính: tồn khả dụng, giá trị chưa ra hóa đơn."""
        if entity == "stock" and "on_hand" in row:
            held = self._run("SELECT coalesce(sum(CAST(data ->> 'quantity' AS numeric)), 0) FROM fake_source.record WHERE system_id = :s "
                             "AND entity = 'reservation' AND NOT cancelled AND data ->> 'product_id' = :p", p=row["product_id"]).scalar_one()
            held = int(held) if held == int(held) else float(held)
            return {**row, "reserved": held, "available": row["on_hand"] - held}
        if entity == "order" and "amount_to_invoice" not in row:
            # Hóa đơn có thể nằm ở phần mềm khác; coi như hai phần mềm đã báo cho nhau.
            invoiced = self._run("SELECT count(*) FROM fake_source.record WHERE entity = 'einvoice' AND data ->> 'order_id' = :o",
                                 o=row.get("order_id")).scalar_one()
            return {**row, "amount_to_invoice": 0 if invoiced else row.get("amount", 0)}
        return row

    def refuses_to_write(self, entity: str, by: str | None = None) -> str | None:
        return None

    def write(self, entity: str, op: str, data: dict, *, key: str, by: str | None) -> dict:
        self._fault(entity, op, "before")
        if op == "create":
            field, prefix = IDS.get(entity, ("id", entity.upper()))
            n = self._run("SELECT nextval('fake_source.record_n_seq')").scalar_one()
            made = {**data, field: f"{prefix}-{n:04d}"}
            self._run("INSERT INTO fake_source.record (n, system_id, entity, data, key, by) VALUES (:n, :s, :e, CAST(:d AS jsonb), :k, :b)",
                      n=n, e=entity, d=json.dumps(made, ensure_ascii=False), k=key, b=by)
        elif op == "update":
            field = IDS.get(entity, ("id", ""))[0]
            made = self._run("UPDATE fake_source.record SET data = data || CAST(:d AS jsonb) WHERE system_id = :s AND entity = :e AND data ->> :f = :i RETURNING data",
                             e=entity, d=json.dumps(data, ensure_ascii=False), f=field, i=data[field]).scalar_one_or_none()
            if made is None:
                raise SourceRefused("Phần mềm nguồn không còn bản ghi này")
        elif op == "cancel":
            made = data
            match = {k: v for k, v in data.items() if k.endswith("_id")}
            self._run("""UPDATE fake_source.record SET cancelled = true, data = data || '{"status": "cancelled"}' """
                      "WHERE system_id = :s AND entity = :e AND data @> CAST(:m AS jsonb)", e=entity, m=json.dumps(match))
        else:
            raise NotImplementedError(op)
        self._fault(entity, op, "after")
        return made

    def find_by_key(self, entity: str, key: str) -> dict | None:
        self._fault(entity, "read", "before")
        return self._run("SELECT data FROM fake_source.record WHERE system_id = :s AND entity = :e AND key = :k ORDER BY n LIMIT 1",
                         e=entity, k=key).scalar_one_or_none()


class FakeSources(Mapping[str, FakeAdapter]):
    """Nguồn giả cho mọi component system, chung một nhóm kết nối. Bản phát hành khai hệ thống nào thì có ngay hệ thống đó."""

    def __init__(self, url: str):
        self._db = sa.create_engine(url, isolation_level="AUTOCOMMIT", pool_pre_ping=True)

    def __getitem__(self, system_id: str) -> FakeAdapter:
        return FakeAdapter(self._db, system_id)

    def __iter__(self) -> Iterator[str]:
        return iter(())

    def __len__(self) -> int:
        return 0

    def prepare(self) -> None:
        self[""].prepare()

    def close(self) -> None:
        self._db.dispose()
