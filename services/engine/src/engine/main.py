"""Worker của một bản chạy: `python -m engine.main`.

Đọc DATABASE_URL, TEMPORAL_ADDRESS, BUNDLE_VERSION. Temporal hay CSDL chưa lên thì chờ. Chưa có bản phát hành cũng chạy:
hồ sơ đầu tiên tới sau bản đó.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from contextlib import suppress
from datetime import timedelta

import sqlalchemy as sa
from google.protobuf.duration_pb2 import Duration
from temporalio.api.enums.v1 import TaskQueueType
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.workflowservice.v1 import DescribeNamespaceRequest, DescribeTaskQueueRequest, RegisterNamespaceRequest
from temporalio.client import Client
from temporalio.service import RPCError, RPCStatusCode

from .ai import Ai
from .connections import Connections, recheck
from .desk import TASK_QUEUE
from .reader import Reader
from .sources import Sources
from .vault import open_box
from .worker import open_database, serve

NAMESPACE = "default"
KEEP_FINISHED = timedelta(days=3)  # diễn biến của hồ sơ đã nằm trong CSDL; lịch sử của Temporal chỉ để tìm lỗi
BEAT_EVERY = 10.0
log = logging.getLogger(__name__)


async def connect(address: str) -> Client:
    """Chờ tới khi Temporal trả lời và có namespace."""
    while True:
        try:
            client = await Client.connect(address, namespace=NAMESPACE)
            await _ensure_namespace(client)
            return client
        except (RPCError, RuntimeError) as e:
            log.info("chờ Temporal: %s", e)
            await asyncio.sleep(1)


async def _ensure_namespace(client: Client) -> None:
    try:
        await client.workflow_service.describe_namespace(DescribeNamespaceRequest(namespace=NAMESPACE))
    except RPCError as e:
        if e.status != RPCStatusCode.NOT_FOUND:
            raise
        kept = Duration(seconds=int(KEEP_FINISHED.total_seconds()))
        with suppress(RPCError):
            await client.workflow_service.register_namespace(RegisterNamespaceRequest(namespace=NAMESPACE, workflow_execution_retention_period=kept))
        raise  # Temporal cần vài giây mới nhận namespace mới: hỏi lại


async def beat(client: Client, engine: sa.Engine, version: str, task_queue: str) -> None:
    """Ghi vào CSDL rằng worker còn sống và Temporal giao được việc. /api/health đọc ở đó.

    Phải hỏi về hàng đợi: namespace thì cửa trước của Temporal tự trả lời, cả khi phần giao việc chưa chạy.
    """
    queue = DescribeTaskQueueRequest(namespace=NAMESPACE, task_queue=TaskQueue(name=task_queue),
                                     task_queue_type=TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW)
    while True:
        try:
            await client.workflow_service.describe_task_queue(queue, timeout=timedelta(seconds=5))
            await asyncio.to_thread(_write_beat, engine, version)
        except (RPCError, sa.exc.SQLAlchemyError) as e:
            log.warning("chưa báo được là còn sống: %s", e)
        await asyncio.sleep(BEAT_EVERY)


def _write_beat(engine: sa.Engine, version: str) -> None:
    with engine.begin() as c:
        c.execute(sa.text("INSERT INTO runtime.worker_beat (bundle_version, at) VALUES (:v, now()) "
                          "ON CONFLICT (one) DO UPDATE SET bundle_version = excluded.bundle_version, at = excluded.at"), {"v": version})


async def main() -> None:
    url, version = os.environ["DATABASE_URL"], os.environ.get("BUNDLE_VERSION", "dev")
    task = asyncio.current_task()
    for s in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(s, task.cancel)
    task_queue = os.environ.get("TASK_QUEUE", TASK_QUEUE)
    with suppress(asyncio.CancelledError):
        client = await connect(os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"))
        engine = open_database(url)
        box = open_box(os.environ.get("SECRETS_DIR", "/secrets"))
        connections = Connections(engine, box)
        sources = Sources(engine, url, connections.adapter)
        sources.prepare()
        async with asyncio.TaskGroup() as g:
            g.create_task(beat(client, engine, version, task_queue))
            g.create_task(recheck(connections))
            g.create_task(serve(client, engine, sources, Reader(Ai(engine), box), task_queue=task_queue))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    asyncio.run(main())
