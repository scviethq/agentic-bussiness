"""Giết worker bằng SIGKILL ở những chỗ hiểm nhất, trên Temporal và PostgreSQL thật. Không được ghi trùng, và phải chạy tới xong.

Mỗi test chờ Temporal nhận ra worker đã chết (15 giây), nên chạy bằng `-m slow`.
"""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest
from temporalio.client import Client

from engine.desk import Desk

pytestmark = pytest.mark.slow
LINES = [{"product_id": f"SP-{i}", "quantity": 1} for i in (1, 2, 3)]


class RealTime:
    async def sleep(self, seconds):
        await asyncio.sleep(0.2)


class Workers:
    def __init__(self, url, queue):
        self.command = [sys.executable, str(Path(__file__).with_name("worker_process.py")), url, queue]
        self.process = None

    def start(self):
        self.process = subprocess.Popen(self.command)

    def kill(self):
        self.process.kill()
        self.process.wait()


@pytest.fixture
async def crash(world, engine, database_url, new_office):
    """(office, workers) trên Temporal thật, mỗi test một hàng đợi riêng."""
    client = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"))
    queue = database_url.rsplit("/", 1)[1]
    workers = Workers(database_url, queue)
    workers.start()
    yield new_office(RealTime(), Desk(engine, client, queue), world, patience=75), workers
    workers.kill()
    for r in world.sql("SELECT id FROM runtime.workflow_run WHERE ended_at IS NULL"):  # test hỏng thì đừng để lại luồng treo
        await client.get_workflow_handle(f"run-{r['id']}").terminate("test đã dừng")


async def finish(office, run_id):
    await office.deliver(await office.waiting_delivery(run_id))
    await office.status(run_id, "done")
    return {e: len(office.world.rows(e)) for e in ("order", "reservation", "einvoice")}


@pytest.mark.parametrize(("entity", "when"), [("order", "before"), ("order", "after"), ("reservation", "after"), ("einvoice", "after")])
async def test_kill_during_a_write(crash, world, entity, when):
    office, workers = crash
    world.fail(entity, "create", when, "hold")
    run_id = await office.order(items=LINES)
    if entity == "einvoice":
        await office.deliver(await office.waiting_delivery(run_id))
    await office.until(lambda: world.sql("SELECT 1 FROM fake_source.fault WHERE left_times = 0"), "lệnh ghi đang đứng")
    workers.kill()
    assert len(world.rows(entity)) == (when == "after")
    workers.start()
    if entity == "einvoice":
        await office.status(run_id, "done")
        counts = {e: len(world.rows(e)) for e in ("order", "reservation", "einvoice")}
    else:
        counts = await finish(office, run_id)
    assert counts == {"order": 1, "reservation": 3, "einvoice": 1}


async def test_kill_while_waiting_for_approval(crash, world):
    """Bấm duyệt lúc không có worker nào đang chạy. Worker lên là chạy tiếp."""
    office, workers = crash
    run_id = await office.order(discount=8, items=LINES)
    ask = await office.approval(run_id)
    workers.kill()
    await office.desk.decide(str(ask["id"]), "u_head", "approved")
    await asyncio.sleep(1)
    assert world.rows("order") == []
    workers.start()
    assert await finish(office, run_id) == {"order": 1, "reservation": 3, "einvoice": 1}
