"""Worker Temporal cho hàng đợi provisioning. Chạy từ gốc kho: uv run python -m control.worker"""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.worker import Worker

from control.db import make_engine, make_session_factory
from control.provisioning.activities import ProvisionActivities
from control.provisioning.starter import WORKFLOWS
from control.provisioning.workflow import TASK_QUEUE
from control.servers import make_driver
from control.settings import Settings


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    engine = make_engine(settings.database_url)
    activities = ProvisionActivities(make_session_factory(engine), lambda server: make_driver(server, settings), settings)
    client = await Client.connect(settings.temporal_address)
    with ThreadPoolExecutor(max_workers=4) as pool:
        worker = Worker(client, task_queue=TASK_QUEUE, workflows=list(set(WORKFLOWS.values())),
                        activities=activities.all(), activity_executor=pool)
        await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
