"""Đổi khóa mã hóa của bản chạy, và mã hóa lại mọi thứ đang nằm dưới khóa cũ."""
from __future__ import annotations

import json
from collections.abc import Callable

import sqlalchemy as sa

from . import trace
from .privacy import normal
from .vault import Vault

#: Mọi chỗ trong CSDL có thứ mã hóa bằng khóa của bản chạy: bảng, khóa chính, cột, và chữ gắn vào bản mã.
SEALED: list[tuple[str, tuple[str, ...], str, Callable[[sa.RowMapping], str]]] = [
    ("registry.account", ("user_id",), "totp_sealed", lambda r: f"totp:{r['user_id']}"),
    ("registry.connection", ("system_id",), "key_sealed", lambda r: "connection:" + json.dumps([r["system_id"], r["url"], r["database"], r["login"]])),
    ("registry.sso", ("one",), "secret_sealed", lambda r: "sso:" + json.dumps([r["kind"], r["place"], r["client_id"]])),
    ("privacy.entry", ("code", "part", "lookup"), "sealed", lambda r: f"{r['code']}.{r['part']}"),
]


def rotate(engine: sa.Engine, vault: Vault, by: str) -> int:
    """Trả số chỗ đã mã hóa lại. Không ai ghi được vào các bảng này cho tới khi xong, còn đọc thì vẫn được."""
    with engine.begin() as c:
        c.execute(sa.text(f"LOCK TABLE {', '.join(table for table, *_ in SEALED)} IN SHARE ROW EXCLUSIVE MODE"))
        vault.turn()  # hỏng sau dòng này thì CSDL còn dưới khóa cũ, vẫn mở được, và lần khởi động sau `settle` làm nốt
        count = _reseal(c, vault)
        trace.audit(c, by, "key.rotated", resealed=count)
    return count


def settle(engine: sa.Engine, vault: Vault) -> int:
    """Lúc khởi động: làm nốt lần đổi khóa bị ngắt, hoặc đưa bản sao lưu lấy từ trước khi đổi khóa về khóa đang dùng."""
    if len(vault.boxes()) == 1:
        return 0
    with engine.begin() as c:
        return _reseal(c, vault)


def _reseal(c: sa.Connection, vault: Vault) -> int:
    """Thứ không khóa nào mở được thì để nguyên."""
    now, count = vault.boxes()[0], 0
    for table, key, column, about in SEALED:
        here = " AND ".join(f"{k} = :{k}" for k in key)
        rows = c.execute(sa.text(f"SELECT * FROM {table} WHERE {column} IS NOT NULL").execution_options(yield_per=500)).mappings()
        for row in rows:
            if now.open(row[column], about(row)) is not None or (text := vault.open(row[column], about(row))) is None:
                continue
            new, at = {column: now.seal(text, about(row))}, {k: row[k] for k in key}
            if table == "privacy.entry":
                new["lookup"] = now.mark(normal(row["part"], text))
                if c.execute(sa.text(f"SELECT 1 FROM privacy.entry WHERE {here}"), at | {"lookup": new["lookup"]}).first():
                    c.execute(sa.text(f"DELETE FROM privacy.entry WHERE {here}"), at)  # giá trị này đã được ghi lại bằng khóa mới
                    continue
            c.execute(sa.text(f"UPDATE {table} SET {', '.join(f'{k} = :new_{k}' for k in new)} WHERE {here}"), {f"new_{k}": v for k, v in new.items()} | at)
            count += 1
    return count
