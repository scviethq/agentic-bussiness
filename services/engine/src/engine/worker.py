"""Tiến trình chạy luồng: nhận việc từ Temporal, và cứ 30 giây nhắc lại những gì bị lỡ."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import sqlalchemy as sa
from adapters import Adapter
from temporalio.client import Client
from temporalio.worker import Worker

from .activities import Activities, AgentRunner
from .desk import TASK_QUEUE, Desk
from .gateway import Gateway
from .workflow import BusinessRun

ACTIVITIES = 10  # số bước chạm ra ngoài làm cùng lúc
SWEEP_EVERY = 30.0
log = logging.getLogger(__name__)


def open_database(url: str) -> sa.Engine:
    """Mỗi lệnh ghi giữ một kết nối cho khóa và một để ghi, nên phải đủ hai kết nối cho mỗi bước đang chạy."""
    return sa.create_engine(url, pool_size=2 * ACTIVITIES, max_overflow=5, pool_pre_ping=True)


def make_worker(client: Client, engine: sa.Engine, adapters: Mapping[str, Adapter], agent_runner: AgentRunner | None = None,
                task_queue: str = TASK_QUEUE) -> Worker:
    a = Activities(engine, Gateway(engine, adapters), agent_runner)
    return Worker(client, task_queue=task_queue, workflows=[BusinessRun],
                  activities=[a.begin, a.finish, a.call_tool, a.undo_with_tool, a.ask_rule, a.run_agent, a.allow_again,
                              a.open_task, a.open_approval, a.open_wait, a.look, a.remind, a.notify],
                  activity_executor=ThreadPoolExecutor(ACTIVITIES), max_concurrent_activities=ACTIVITIES,
                  graceful_shutdown_timeout=timedelta(seconds=10))


async def serve(client: Client, engine: sa.Engine, adapters: Mapping[str, Adapter], agent_runner: AgentRunner | None = None,
                task_queue: str = TASK_QUEUE) -> None:
    """Chạy tới khi bị hủy."""
    desk = Desk(engine, client, task_queue)
    async with make_worker(client, engine, adapters, agent_runner, task_queue):
        while True:
            try:
                await desk.sweep()
            except Exception:
                log.exception("quét hồ sơ lỡ bị lỗi, lần sau làm lại")
            await asyncio.sleep(SWEEP_EVERY)
