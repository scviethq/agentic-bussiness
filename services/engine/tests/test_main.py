"""Tiến trình worker của một bản chạy, chạy thật ở tiến trình riêng với Temporal và PostgreSQL của máy phát triển."""

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
import uuid

import pytest
from adapters.fake import FakeSources
from engine.desk import Desk
from engine.demo import EXAMPLE, put_release
from temporalio.client import Client

TEMPORAL = os.environ.get("TEMPORAL_ADDRESS", "localhost:7233")
BEAT = "SELECT bundle_version, at > now() - interval '45 seconds' AS alive FROM runtime.worker_beat"


@pytest.fixture
def worker(database_url, tmp_path):
    queue, started = f"main-{uuid.uuid4().hex[:8]}", []

    def start(version="9.9.9"):
        env = {**os.environ, "DATABASE_URL": database_url, "TEMPORAL_ADDRESS": TEMPORAL, "BUNDLE_VERSION": version, "TASK_QUEUE": queue, "SECRETS_DIR": str(tmp_path)}
        started.append(subprocess.Popen([sys.executable, "-m", "engine.main"], env=env, stderr=subprocess.PIPE, text=True))
        return started[-1]

    start.queue = queue
    yield start
    for p in started:
        p.kill()
        p.wait()


def until(look, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if got := look():
            return got
        time.sleep(0.2)
    raise AssertionError("chờ mãi không thấy")


@pytest.fixture
def sql(engine):
    import sqlalchemy as sa

    def run(text, **params):
        with engine.begin() as c:
            r = c.execute(sa.text(text), params)
            return r.mappings().all() if r.returns_rows else None

    return run


def test_worker_waits_for_the_first_release(worker, sql):
    p = worker()
    [beat] = until(lambda: sql(BEAT))
    assert dict(beat) == {"bundle_version": "9.9.9", "alive": True} and p.poll() is None


async def test_worker_runs_orders_after_the_release_arrives(worker, sql, engine, staff, database_url, tmp_path):
    worker()
    await asyncio.to_thread(until, lambda: sql(BEAT))
    doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    put_release(engine, doc)
    sql("UPDATE registry.app_user SET trial = true")  # người thật không đọc nguồn giả
    sources = FakeSources(database_url)
    sources.prepare()
    sources["sys_1"].seed("product", [{"product_id": "SP-1", "product_code": "B1", "price": 10_000_000, "floor_price": 9_000_000}])
    desk = Desk(engine, await Client.connect(TEMPORAL), worker.queue)
    run_id = await desk.start("wf_quick_order", "u_sale", "ou_trade_sales",
                              {"customer_id": "KH-1", "discount": 8, "items": [{"product_id": "SP-1", "quantity": 1}]}, "r1")
    await asyncio.to_thread(until, lambda: sql("SELECT 1 FROM runtime.approval WHERE run_id = :r", r=run_id))


def test_stops_when_asked(worker, sql):
    p = worker()
    until(lambda: sql(BEAT))
    p.send_signal(signal.SIGTERM)
    assert p.wait(timeout=15) == 0


def test_any_system_has_a_fake_source(database_url, tmp_path):
    sources = FakeSources(database_url)
    sources.prepare()
    sources["sys_9"].seed("product", [{"product_id": "A"}])
    assert "sys_1" in sources and sources["sys_9"].read("product") == [{"product_id": "A"}] and sources["sys_1"].read("product") == []
    sources.close()
