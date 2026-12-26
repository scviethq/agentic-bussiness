import os
import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from instance_api.db import run_migrations
from instance_api.main import create_app
from instance_api.settings import Settings

ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL", "postgresql+psycopg://dev:dev@localhost:55433/postgres")


@pytest.fixture(scope="session")
def database_url():
    name = f"test_instance_{uuid.uuid4().hex[:12]}"
    admin = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    url = ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"
    run_migrations(url)
    yield url
    with admin.connect() as c:
        c.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture(scope="session")
def engine(database_url):
    e = sa.create_engine(database_url)
    yield e
    e.dispose()


@pytest.fixture(autouse=True)
def clean(engine):
    with engine.begin() as c:
        c.execute(sa.text("TRUNCATE registry.instance_identity, design.release"))


@pytest.fixture
def settings(database_url):
    return Settings(database_url=database_url, instance_id="inst-test-1", business_name="Công ty Thử", release_public_keys=[])


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


def count_rows(engine, table: str) -> int:
    with engine.connect() as c:
        return c.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one()


@pytest.fixture
def rows():
    return count_rows
