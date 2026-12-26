import os
import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from release_signing import generate_keypair

from control.api import create_app
from control.db import make_engine, make_session_factory, run_migrations
from control.settings import Settings

ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL", "postgresql+psycopg://dev:dev@localhost:55433/postgres")
TOKEN = "test-admin-token"


@pytest.fixture(scope="session")
def database_url():
    name = f"test_control_{uuid.uuid4().hex[:12]}"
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
    e = make_engine(database_url)
    yield e
    e.dispose()


@pytest.fixture(autouse=True)
def clean(engine):
    # TRUNCATE không chạy trigger theo dòng, nên dọn được cả bảng chỉ-ghi-thêm giữa các test.
    with engine.begin() as c:
        c.execute(sa.text(
            'TRUNCATE registry.business, registry.instance, design.draft, design.release, design.deployment, '
            'identity."user", identity.business_member, audit.entry CASCADE'
        ))


@pytest.fixture(scope="session")
def signing_keys():
    return generate_keypair()


@pytest.fixture
def settings(database_url, signing_keys, tmp_path):
    return Settings(
        database_url=database_url,
        control_admin_token=TOKEN,
        bootstrap_admin_email="admin@example.vn",
        signing_private_key=signing_keys[0],
        signing_public_keys=[signing_keys[1]],
        runtime_dir=tmp_path / "instances",
    )


class FakeStarter:
    def __init__(self):
        self.calls: list[str] = []
        self._error: Exception | None = None

    def fail_with(self, error: Exception | None) -> None:
        self._error = error

    def start_provision(self, instance_id: str) -> None:
        if self._error is not None:
            raise self._error
        self.calls.append(instance_id)


@pytest.fixture
def starter():
    return FakeStarter()


@pytest.fixture
def raw_client(settings, starter):
    with TestClient(create_app(settings, starter)) as c:
        yield c


@pytest.fixture
def client(raw_client):
    raw_client.headers["Authorization"] = f"Bearer {TOKEN}"
    return raw_client


@pytest.fixture
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture
def session(session_factory):
    with session_factory() as s:
        yield s


@pytest.fixture
def create_business(client):
    def make(slug="duc-anh", name="Công ty Đức Anh", business_types=("wholesale",), modules=("sales", "inventory"), **extra):
        r = client.post("/api/businesses", json={"name": name, "slug": slug, "business_types": list(business_types),
                                                 "modules": list(modules), **extra})
        assert r.status_code == 201, r.text
        return r.json()

    return make
