"""Chạy thử một đơn của doanh nghiệp mẫu Minh Phát và kể lại từng bước bằng tiếng Việt.

    uv run python -m engine.demo --discount 8

Phần mềm nguồn là giả. Người duyệt và kho được bấm hộ. CSDL tạm, xong thì xóa.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa
from adapters.fake import FakeAdapter
from core.worktime import LOCAL
from temporalio.client import Client

from . import people
from .desk import Desk, NotAllowed
from .releases import current
from .worker import make_worker, open_database

EXAMPLE = Path(__file__).resolve().parents[4] / "schemas/blueprint/v1/examples/minh-phat.json"
ADMIN_URL = "postgresql+psycopg://dev:dev@localhost:55433/postgres"
PEOPLE = {
    "u_sale": ("Lan", "role_sales_rep", "ou_trade_sales"),
    "u_admin": ("Hoa", "role_sales_admin", "ou_trade_sales"),
    "u_head": ("Bình", "role_dept_head", "ou_trade_sales"),
    "u_head_eng": ("Sơn", "role_dept_head", "ou_mfg_eng"),
    "u_director": ("Minh", "role_company_director", "ou_trade"),
    "u_director_mfg": ("Tùng", "role_company_director", "ou_mfg"),
    "u_accountant": ("Thu", "role_chief_accountant", "ou_trade"),
    "u_owner": ("Phát", "role_group_leader", "ou_group"),
}
#: Dữ liệu ở hai phần mềm nguồn giả: sys_1 là NetSuite, sys_3 là Odoo.
CATALOG_ROWS = {
    "sys_1": {
        "product": [{"product_id": f"SP-{i}", "product_code": f"B{i}", "product_name": f"Máy bơm {i}", "price": 10_000_000, "floor_price": 9_000_000} for i in (1, 2, 3)],
        "stock": [{"product_id": f"SP-{i}", "warehouse_id": "K1", "on_hand": 10} for i in (1, 2, 3)],
        "receivable": [{"customer_id": "KH-1", "amount": 0, "credit_limit": 100_000_000}, {"customer_id": "KH-2", "amount": 0, "credit_limit": 9_000_000_000}],
    },
    "sys_3": {"customer": [{"customer_id": "KH-1", "name": "Đại lý Một"}, {"customer_id": "KH-2", "name": "Đại lý Hai"}]},
}


def hire(engine: sa.Engine) -> None:
    with engine.begin() as c:
        for user_id, (name, role, unit) in PEOPLE.items():
            c.execute(sa.text("INSERT INTO registry.app_user (id, name) VALUES (:u, :n)"), {"u": user_id, "n": name})
            c.execute(sa.text("INSERT INTO registry.user_role VALUES (:u, :r, :o)"), {"u": user_id, "r": role, "o": unit})


def put_release(engine: sa.Engine, doc: dict) -> int:
    """Đưa một bản phát hành vào CSDL, như thể trung tâm vừa gửi. Trả số thứ tự."""
    with engine.begin() as c:
        return c.execute(sa.text(
            "INSERT INTO design.release (seq, version, payload, signature, key_id) SELECT coalesce(max(seq), 0) + 1, coalesce(max(seq), 0) + 1, "
            "CAST(:p AS jsonb), 'x', 'x' FROM design.release RETURNING seq"), {"p": json.dumps({"blueprint": doc}, ensure_ascii=False)}).scalar_one()


def open_sources(url: str) -> dict[str, FakeAdapter]:
    return {system: FakeAdapter(url, system) for system in CATALOG_ROWS}


def fill(sources: dict[str, FakeAdapter]) -> None:
    next(iter(sources.values())).prepare()
    for system, tables in CATALOG_ROWS.items():
        for entity, rows in tables.items():
            sources[system].seed(entity, rows)


class Demo:
    def __init__(self, engine: sa.Engine, desk: Desk, sources: dict[str, FakeAdapter]):
        self.engine, self.desk, self.sources = engine, desk, sources
        self.told = 0

    async def play(self, discount: float) -> None:
        run_id = await self.desk.start("wf_quick_order", "u_sale", "ou_trade_sales", {
            "customer_id": "KH-1", "discount": discount,
            "items": [{"product_id": "SP-1", "quantity": 2}, {"product_id": "SP-2", "quantity": 1}]}, str(uuid.uuid4()))
        while True:
            # Đọc trạng thái trước rồi mới kể, để không sót những dòng cuối.
            ended = self.rows("SELECT ended_at FROM runtime.workflow_run WHERE id = :r", run_id)[0]["ended_at"]
            await self.tell(run_id)
            if ended:
                break
            await self.press(run_id)
            await asyncio.sleep(0.2)
        for entity, label in (("order", "đơn bán"), ("reservation", "dòng giữ hàng"), ("einvoice", "hóa đơn")):
            source = self.sources["sys_3" if entity == "order" else "sys_1"]
            print(f"Ở phần mềm nguồn: {len([r for r in source.read(entity) if r.get('status') != 'cancelled'])} {label}")

    def rows(self, sql: str, run_id: str) -> list[sa.RowMapping]:
        with self.engine.connect() as c:
            return list(c.execute(sa.text(sql), {"r": run_id}).mappings())

    async def tell(self, run_id: str) -> None:
        lines = await self.desk.explain(run_id)
        for x in lines[self.told:]:
            print(f"{x.at.astimezone(LOCAL):%H:%M:%S}  {x.step + ': ' if x.step else ''}{x.text}")
        self.told = len(lines)

    async def press(self, run_id: str) -> None:
        """Bấm hộ người đang được chờ: duyệt, giao hàng; hồ sơ kẹt thì chủ hủy."""
        for a in self.rows("SELECT * FROM runtime.approval WHERE run_id = :r AND status = 'open'", run_id):
            with self.engine.connect() as c:
                who = people.eligible(c, current(self.engine).program, a["levels"][a["level"]], "ou_trade_sales", {"u_sale"})
            await self.desk.decide(str(a["id"]), who[0], "approved", "Đồng ý, chạy thử")
        for w in self.rows("SELECT match FROM runtime.event_wait WHERE run_id = :r AND event_id IS NULL AND seen_at IS NULL", run_id):
            await self.desk.receive_event(str(uuid.uuid4()), "inventory.delivered", "mi_kho1", w["match"], datetime.now(UTC))
        for _ in self.rows("SELECT 1 FROM runtime.task WHERE run_id = :r AND kind = 'stuck' AND status = 'open'", run_id):
            await self.desk.resolve(run_id, "u_owner", "cancel", "Chạy thử bị kẹt nên dừng")


async def main(discount: float) -> None:
    from instance_api.db import run_migrations  # chỉ có trong kho phát triển và trong image của bản chạy

    client = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"))
    admin = sa.create_engine(os.environ.get("TEST_PG_ADMIN_URL", ADMIN_URL), isolation_level="AUTOCOMMIT")
    name = f"demo_{uuid.uuid4().hex[:12]}"
    url = admin.url.set(database=name).render_as_string(hide_password=False)
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    try:
        run_migrations(url)
        engine, sources = open_database(url), open_sources(url)
        hire(engine)
        fill(sources)
        put_release(engine, json.loads(EXAMPLE.read_text(encoding="utf-8")))
        async with make_worker(client, engine, sources, task_queue=name):
            await Demo(engine, Desk(engine, client, name), sources).play(discount)
        engine.dispose()
        for s in sources.values():
            s.close()
    finally:
        with admin.connect() as c:
            c.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m engine.demo", description="Chạy thử một đơn của doanh nghiệp mẫu Minh Phát.")
    parser.add_argument("--discount", type=float, default=8, help="chiết khấu, từ 0 đến 100 (mặc định 8)")
    chosen = parser.parse_args().discount
    try:
        asyncio.run(main(int(chosen) if chosen == int(chosen) else chosen))
    except NotAllowed as e:
        sys.exit(str(e))
    except (RuntimeError, sa.exc.OperationalError) as e:
        sys.exit(f"Chưa nối được PostgreSQL hoặc Temporal. Bật bằng: docker compose -f dev/compose.yaml up -d\nChi tiết: {str(e).splitlines()[0]}")
