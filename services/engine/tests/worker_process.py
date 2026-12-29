"""Một worker thật ở tiến trình riêng, để test giết nó: `python worker_process.py <CSDL> <hàng đợi>`."""

import asyncio
import os
import sys

from engine.demo import open_sources
from engine.worker import open_database, serve
from temporalio.client import Client


async def main(url: str, queue: str) -> None:
    client = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"))
    await serve(client, open_database(url), open_sources(url), task_queue=queue)


asyncio.run(main(*sys.argv[1:]))
