import copy
import json
import os
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa

from instance_api.db import run_migrations

ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL", "postgresql+psycopg://dev:dev@localhost:55433/postgres")
EXAMPLES = Path(__file__).resolve().parents[3] / "schemas" / "blueprint" / "v1" / "examples"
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


@pytest.fixture(scope="session")
def admin():
    e = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    yield e
    e.dispose()


@pytest.fixture(scope="session")
def template(admin):
    """CSDL mẫu đã migrate; mỗi test chép ra một bản riêng."""
    name = f"test_engine_tpl_{uuid.uuid4().hex[:10]}"
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    run_migrations(ADMIN_URL.rsplit("/", 1)[0] + f"/{name}")
    yield name
    with admin.connect() as c:
        c.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture
def database_url(admin, template):
    name = f"test_engine_{uuid.uuid4().hex[:12]}"
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}" TEMPLATE "{template}"'))
    yield ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"
    with admin.connect() as c:
        c.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture
def engine(database_url):
    from engine.worker import open_database

    e = open_database(database_url)
    yield e
    e.dispose()


@pytest.fixture(scope="session")
def _example():
    return json.loads((EXAMPLES / "minh-phat.json").read_text(encoding="utf-8"))


@pytest.fixture
def minh_phat(_example):
    return copy.deepcopy(_example)


@pytest.fixture
def publish(engine):
    """Đưa một bản phát hành vào CSDL bản chạy, như thể trung tâm vừa gửi. Trả số thứ tự."""

    def put(doc: dict) -> int:
        with engine.begin() as c:
            return c.execute(sa.text(
                "INSERT INTO design.release (seq, version, payload, signature, key_id) SELECT coalesce(max(seq), 0) + 1, coalesce(max(seq), 0) + 1, "
                "CAST(:p AS jsonb), 'x', 'x' FROM design.release RETURNING seq"), {"p": json.dumps({"blueprint": doc}, ensure_ascii=False)}).scalar_one()

    return put


@pytest.fixture
def staff(engine):
    with engine.begin() as c:
        for uid, (name, role, unit) in PEOPLE.items():
            c.execute(sa.text("INSERT INTO registry.app_user (id, name) VALUES (:u, :n)"), {"u": uid, "n": name})
            c.execute(sa.text("INSERT INTO registry.user_role VALUES (:u, :r, :o)"), {"u": uid, "r": role, "o": unit})
    return PEOPLE


@pytest.fixture
def program(minh_phat):
    from core.catalog import load_catalog
    from core.compiler import compile_blueprint

    return compile_blueprint(minh_phat, load_catalog())


STOCK = 10
CATALOG_ROWS = {
    "sys_1": {
        "product": [{"product_id": f"SP-{i}", "product_code": f"B{i}", "product_name": f"Máy bơm {i}", "price": 10_000_000, "floor_price": 9_000_000} for i in (1, 2, 3)],
        "stock": [{"product_id": f"SP-{i}", "warehouse_id": "K1", "on_hand": STOCK} for i in (1, 2, 3)],
        "receivable": [{"customer_id": "KH-1", "amount": 0, "credit_limit": 100_000_000}, {"customer_id": "KH-2", "amount": 0, "credit_limit": 9_000_000_000}],
    },
    "sys_3": {"customer": [{"customer_id": "KH-1", "name": "Đại lý Một"}, {"customer_id": "KH-2", "name": "Đại lý Hai"}]},
}


class World:
    """Một doanh nghiệp đang chạy: bản phát hành đã nhận, người dùng, và hai phần mềm nguồn giả (NetSuite sys_1, Odoo sys_3)."""

    def __init__(self, engine, url, publish):
        from adapters.fake import FakeAdapter

        self.engine, self.url, self.publish = engine, url, publish
        self.sources = {s: FakeAdapter(url, s) for s in CATALOG_ROWS}
        self.sources["sys_1"].prepare()
        for system, tables in CATALOG_ROWS.items():
            for entity, rows in tables.items():
                self.sources[system].seed(entity, rows)

    def source(self, entity):
        return self.sources["sys_3" if entity in ("order", "customer") else "sys_1"]

    def rows(self, entity, **where):
        return self.source(entity).read(entity, **where)

    def fail(self, entity, *args, **kw):
        self.source(entity).fail(entity, *args, **kw)

    def sql(self, text, **params):
        with self.engine.begin() as c:
            r = c.execute(sa.text(text), params)
            return r.mappings().all() if r.returns_rows else None

    def new_run(self, workflow_id="wf_quick_order", unit="ou_trade_sales", requester="u_sale"):
        run_id = str(uuid.uuid4())
        self.sql("INSERT INTO runtime.workflow_run (id, request_id, workflow_id, release_seq, org_unit_id, requester, input, status) "
                 "VALUES (:i, :q, :w, (SELECT max(seq) FROM design.release), :o, :u, '{}', 'running')", i=run_id, q=run_id, w=workflow_id, o=unit, u=requester)
        return run_id


@pytest.fixture
def world(engine, database_url, publish, staff, minh_phat):
    publish(minh_phat)
    w = World(engine, database_url, publish)
    yield w
    for s in w.sources.values():
        s.close()


class Office:
    """Một ngày làm việc: luồng chạy trên Temporal tua giờ, người dùng bấm qua `Desk`."""

    def __init__(self, env, desk, world):
        self.env, self.desk, self.world = env, desk, world

    async def order(self, discount=3, customer="KH-2", items=None, user="u_sale", request_id=None):
        items = items or [{"product_id": "SP-1", "quantity": 2}]
        return await self.desk.start("wf_quick_order", user, "ou_trade_sales", {"customer_id": customer, "items": items, "discount": discount},
                                     request_id or str(uuid.uuid4()))

    async def until(self, look, what="điều đang chờ"):
        """Chờ tới khi `look()` có kết quả, mỗi lần tua một giây."""
        import time

        give_up = time.monotonic() + 30
        while time.monotonic() < give_up:
            if got := look():
                return got
            await self.env.sleep(1)
        raise AssertionError(f"Chờ mãi không thấy {what}: {self.world.sql('SELECT status, reason FROM runtime.workflow_run')}")

    def run(self, run_id):
        return self.world.sql("SELECT * FROM runtime.workflow_run WHERE id = :r", r=run_id)[0]

    async def status(self, run_id, want):
        await self.until(lambda: self.run(run_id)["status"] == want, f"trạng thái {want}")
        return self.run(run_id)

    async def approval(self, run_id, level=0):
        rows = await self.until(lambda: self.world.sql("SELECT * FROM runtime.approval WHERE run_id = :r AND status = 'open' AND level = :l", r=run_id, l=level), "hồ sơ duyệt")
        return rows[0]

    async def task(self, run_id, kind="human"):
        rows = await self.until(lambda: self.world.sql("SELECT * FROM runtime.task WHERE run_id = :r AND status = 'open' AND kind = :k", r=run_id, k=kind), f"việc {kind}")
        return rows[0]

    async def waiting_delivery(self, run_id):
        await self.until(lambda: self.world.sql("SELECT 1 FROM runtime.event_wait WHERE run_id = :r AND seen_at IS NULL", r=run_id), "bước chờ giao hàng")
        return self.world.rows("order")[-1]["order_id"]

    async def deliver(self, order_id, event_id=None):
        from datetime import UTC, datetime

        await self.desk.receive_event(event_id or str(uuid.uuid4()), "inventory.delivered", "mi_kho1", {"order_id": order_id}, datetime.now(UTC))


@pytest.fixture
async def temporal():
    from temporalio.testing import WorkflowEnvironment

    async with await WorkflowEnvironment.start_time_skipping() as env:
        yield env


@pytest.fixture
def office_for(temporal, world):
    return lambda desk: Office(temporal, desk, world)


@pytest.fixture
async def office(temporal, engine, world):
    from engine.desk import Desk
    from engine.worker import make_worker

    async with make_worker(temporal.client, engine, world.sources):
        yield Office(temporal, Desk(engine, temporal.client), world)
