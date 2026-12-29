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

from engine.desk import Desk, NotAllowed
from engine.worker import make_worker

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


async def test_frozen_run_is_reported(world, engine, database_url, new_office, monkeypatch):
    """Lỗi trong mã làm Temporal chạy lại mãi: hồ sơ phải hiện là có lỗi, và tự hết khi mã đã sửa."""
    from core import flow

    client = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"))
    queue = database_url.rsplit("/", 1)[1]
    office = new_office(RealTime(), Desk(engine, client, queue), world)
    async with make_worker(client, engine, world.sources, task_queue=queue):
        run_id = await office.order(discount=8)
        ask = await office.approval(run_id)
        await office.desk.watch()
        assert office.run(run_id)["status"] == "running"
        monkeypatch.setattr(flow._Run, "undo_all", lambda self: {}["lỗi trong mã"])
        await office.desk.decide(str(ask["id"]), "u_head", "rejected", "Không")

        async def watched(status):
            for _ in range(60):
                await office.desk.watch()
                if office.run(run_id)["status"] == status:
                    return office.run(run_id)
                await asyncio.sleep(1)
            raise AssertionError(office.run(run_id))

        assert "Lỗi trong hệ thống" in (await watched("exception"))["reason"]
        with pytest.raises(NotAllowed, match="người vận hành"):
            await office.desk.resolve(run_id, "u_owner", "retry", "Thử")
        monkeypatch.undo()
        assert (await watched("stopped"))["reason"] is None
    assert any("hồ sơ đang đứng" in x.text for x in await office.desk.explain(run_id))
