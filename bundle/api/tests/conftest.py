import os
import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from instance_api.db import run_migrations
from instance_api.main import create_app
from instance_api.settings import Settings
from release_signing import generate_keypair, sign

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
        c.execute(sa.text("TRUNCATE registry.instance_identity, design.release CASCADE"))


@pytest.fixture(scope="session")
def keypair():
    return generate_keypair()


@pytest.fixture
def settings(database_url, keypair, tmp_path):
    return Settings(database_url=database_url, instance_id="inst-test-1", business_name="Công ty Thử",
                    secrets_dir=str(tmp_path / "secrets"), release_public_keys=[keypair[1]])


def design(**business) -> dict:
    """Bản thiết kế nhỏ nhất không có lỗi nào."""
    return {
        "schema_version": "1.3",
        "business": {"name": "Công ty Thử", "business_types": ["retail"], "structure": "small_company"} | business,
        "org_units": {"ou_root": {"kind": "company", "name": "Công ty Thử", "parent_id": None}},
        "systems": {"sys_1": {"no": 1, "name": "Phần mềm chính"}},
        "module_instances": {"mi_ban1": {"type": "sales", "code": "BAN-01", "system_id": "sys_1"}},
        "roles": {},
    }


@pytest.fixture
def nameless() -> dict:
    """Hệ thống chưa đặt tên: K16 chặn."""
    return design() | {"systems": {"sys_1": {"no": 1, "name": ""}}}


def _make_signer(private_b64, instance_id):
    def make(seq=1, version=1, instance_id=instance_id, blueprint=None, **more):
        payload = {
            "seq": seq,
            "version": version,
            "instance_id": instance_id,
            "issued_at": "2026-12-26T09:00:00+07:00",
            "slug": "cong-ty-thu",
            "blueprint": blueprint or design(),
            **more,
        }
        return sign(payload, private_b64).model_dump()

    return make


@pytest.fixture
def signer(keypair, settings):
    """Tạo body SignedRelease đã ký bằng khóa mà bản chạy tin."""
    return _make_signer(keypair[0], settings.instance_id)


@pytest.fixture
def other_signer(settings):
    """Ký bằng một khóa bản chạy không biết."""
    return _make_signer(generate_keypair()[0], settings.instance_id)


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
