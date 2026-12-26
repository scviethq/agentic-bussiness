"""Worker Temporal cho hàng đợi provisioning. Chạy từ gốc kho: uv run python -m control.worker"""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.worker import Worker

from control.db import make_engine, make_session_factory
from control.drivers.base import DeployDriver
from control.drivers.local_compose import LocalComposeDriver
from control.provisioning.activities import ProvisionActivities
from control.provisioning.workflow import TASK_QUEUE, ProvisionInstance
from control.settings import Settings


def make_driver(settings: Settings) -> DeployDriver:
    if settings.driver == "local":
        return LocalComposeDriver(bundle_dir=settings.bundle_dir, runtime_dir=settings.runtime_dir)
    raise ValueError(f"Driver chưa hỗ trợ: {settings.driver}")


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    engine = make_engine(settings.database_url)
    activities = ProvisionActivities(make_session_factory(engine), make_driver(settings), settings)
    client = await Client.connect(settings.temporal_address)
    with ThreadPoolExecutor(max_workers=4) as pool:
        worker = Worker(client, task_queue=TASK_QUEUE, workflows=[ProvisionInstance],
                        activities=activities.all(), activity_executor=pool)
        await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
