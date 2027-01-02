"""Worker Temporal cho hàng đợi provisioning, và vòng hỏi thăm các bản chạy. Chạy từ gốc kho: uv run python -m control.worker"""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import timedelta

from temporalio.client import Client
from temporalio.worker import Worker

from control.db import make_engine, make_session_factory
from control.provisioning.activities import ProvisionActivities
from control.provisioning.starter import ALL_WORKFLOWS
from control.provisioning.workflow import DOCKER_STEPS, TASK_QUEUE, docker_queue
from control.servers import make_driver
from control.settings import Settings
from control.watch import Watcher, forever


SHORT_SLOTS = 16


@asynccontextmanager
async def serve(client: Client, workflows: list, activities: list, queue: str = TASK_QUEUE, docker_slots: int = 4):
    """Hai hàng đợi: lệnh docker chạy lâu và nặng máy nên chỉ docker_slots lệnh một lúc; bước ngắn không phải chờ chúng.

    Số việc nhận về phải bằng số luồng. Nhận nhiều hơn thì việc nằm chờ mà đồng hồ quá giờ vẫn chạy, rồi việc đã bị coi là
    hỏng vẫn được làm sau đó.
    """
    docker = [a for a in activities if a.__name__ in DOCKER_STEPS]
    short = [a for a in activities if a.__name__ not in DOCKER_STEPS]
    grace = timedelta(seconds=1)
    with ThreadPoolExecutor(max_workers=SHORT_SLOTS) as short_pool, ThreadPoolExecutor(docker_slots) as docker_pool:
        async with (Worker(client, task_queue=queue, workflows=workflows, activities=short, activity_executor=short_pool,
                           max_concurrent_activities=SHORT_SLOTS, graceful_shutdown_timeout=grace),
                    Worker(client, task_queue=docker_queue(queue), activities=docker, activity_executor=docker_pool,
                           max_concurrent_activities=docker_slots, graceful_shutdown_timeout=grace)):
            yield


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # nó ghi cả địa chỉ nhận tin báo, mà địa chỉ đó là bí mật
    settings = Settings()
    settings.require_signing_keys()
    engine = make_engine(settings.database_url)
    sessions = make_session_factory(engine)
    activities = ProvisionActivities(sessions, lambda server: make_driver(server, settings, sessions), settings)
    client = await Client.connect(settings.temporal_address)
    async with serve(client, ALL_WORKFLOWS, activities.all()):
        await forever(Watcher(sessions, activities, settings.alert_webhook_url, settings.studio_origin), settings.watch_every_seconds)


if __name__ == "__main__":
    asyncio.run(main())
