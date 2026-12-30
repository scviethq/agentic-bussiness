"""Tiến trình chạy luồng: nhận việc từ Temporal, và cứ 30 giây xem lịch và nhắc lại những gì bị lỡ."""

from __future__ import annotations

import asyncio
import itertools
import logging
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from adapters import Adapter
from temporalio.client import Client
from temporalio.worker import Worker

from . import ai, deliveries
from .activities import Activities, AgentRunner
from .clock import Clock
from .desk import TASK_QUEUE, Desk
from .sources import Sources, drop_abandoned
from .workflow import BusinessRun

ACTIVITIES = 10  # số bước chạm ra ngoài làm cùng lúc
SWEEP_EVERY = 30.0
WATCH_EVERY = 10  # cứ mấy lần quét thì hỏi Temporal có hồ sơ nào đang đứng không
log = logging.getLogger(__name__)


def open_database(url: str) -> sa.Engine:
    """Mỗi lệnh ghi giữ một kết nối cho khóa và một để ghi, nên phải đủ hai kết nối cho mỗi bước đang chạy."""
    return sa.create_engine(url, pool_size=2 * ACTIVITIES, max_overflow=5, pool_pre_ping=True, hide_parameters=True)  # log không được có dữ liệu khách


def make_worker(client: Client, engine: sa.Engine, adapters: Mapping[str, Adapter], agent_runner: AgentRunner | None = None,
                task_queue: str = TASK_QUEUE) -> Worker:
    a = Activities(engine, adapters, agent_runner)
    return Worker(client, task_queue=task_queue, workflows=[BusinessRun],
                  activities=[a.begin, a.finish, a.call_tool, a.undo_with_tool, a.find_written, a.ask_rule, a.fresh_params, a.run_agent, a.allow_again,
                              a.open_task, a.open_approval, a.open_wait, a.look, a.remind, a.notify],
                  activity_executor=ThreadPoolExecutor(ACTIVITIES), max_concurrent_activities=ACTIVITIES,
                  graceful_shutdown_timeout=timedelta(seconds=10))


async def serve(client: Client, engine: sa.Engine, adapters: Mapping[str, Adapter], agent_runner: AgentRunner | None = None,
                task_queue: str = TASK_QUEUE) -> None:
    """Chạy tới khi bị hủy."""
    desk = Desk(engine, client, task_queue)
    clock = Clock(engine, desk)
    async with make_worker(client, engine, adapters, agent_runner, task_queue):
        for turn in itertools.count():
            try:
                await clock.tick(datetime.now(UTC))
            except Exception:
                log.exception("xem lịch bị lỗi, lần sau làm lại")
            try:
                await desk.sweep()
                if turn % WATCH_EVERY == 0:
                    await desk.watch()
                    await asyncio.to_thread(drop_abandoned, engine)
                    await asyncio.to_thread(ai.tidy, engine)
                    if isinstance(adapters, Sources):
                        await deliveries.look(engine, desk, adapters.real())
            except Exception:
                log.exception("quét hồ sơ lỡ bị lỗi, lần sau làm lại")
            await asyncio.sleep(SWEEP_EVERY)
