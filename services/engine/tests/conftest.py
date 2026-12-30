import copy
import json
import os
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa

from engine.demo import PEOPLE, fill, hire, open_sources, put_release
from instance_api.db import run_migrations

ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL", "postgresql+psycopg://dev:dev@localhost:55433/postgres")
EXAMPLES = Path(__file__).resolve().parents[3] / "schemas" / "blueprint" / "v1" / "examples"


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
def patched():
    """Bản sao của bản thiết kế với từng (đường dẫn, giá trị) đặt vào; None là bỏ đi."""

    def go(doc, changes):
        doc = copy.deepcopy(doc)
        for path, value in changes:
            node = doc
            for k in path[:-1]:
                node = node.setdefault(k, {}) if isinstance(node, dict) else node[k]
            if value is None:
                del node[path[-1]]
            else:
                node[path[-1]] = value
        return doc

    return go


@pytest.fixture
def publish(engine):
    """Đưa một bản phát hành vào CSDL bản chạy, như thể trung tâm vừa gửi. Trả số thứ tự."""
    return lambda doc: put_release(engine, doc)


@pytest.fixture
def staff(engine):
    hire(engine)
    return PEOPLE


@pytest.fixture
def program(minh_phat):
    from core.catalog import load_catalog
    from core.compiler import compile_blueprint

    return compile_blueprint(minh_phat, load_catalog())


class World:
    """Một doanh nghiệp đang chạy: bản phát hành đã nhận, người dùng, và hai phần mềm nguồn giả (NetSuite sys_1, Odoo sys_3)."""

    def __init__(self, engine, url, publish):
        self.engine, self.url, self.publish = engine, url, publish
        self.sources = open_sources(url)
        fill(self.sources)

    def program(self):
        from engine.releases import current

        return current(self.engine).program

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

    def __init__(self, env, desk, world, patience=30):
        self.env, self.desk, self.world, self.patience = env, desk, world, patience

    async def order(self, discount=3, customer="KH-2", items=None, user="u_sale", request_id=None):
        items = items or [{"product_id": "SP-1", "quantity": 2}]
        return await self.desk.start("wf_quick_order", user, "ou_trade_sales", {"customer_id": customer, "items": items, "discount": discount},
                                     request_id or str(uuid.uuid4()))

    async def until(self, look, what="điều đang chờ"):
        """Chờ tới khi `look()` có kết quả, mỗi lần tua một giây."""
        import time

        give_up = time.monotonic() + self.patience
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
def new_office():
    return Office


@pytest.fixture
async def office(temporal, engine, world):
    from engine.desk import Desk
    from engine.worker import make_worker

    async with make_worker(temporal.client, engine, world.sources):
        yield Office(temporal, Desk(engine, temporal.client), world)
