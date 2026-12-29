import os
import subprocess
import sys
import uuid

import pytest
import sqlalchemy as sa

from .conftest import ADMIN_URL


@pytest.fixture
def empty_database_url():
    name = f"test_migrate_{uuid.uuid4().hex[:12]}"
    admin = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    yield ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"
    with admin.connect() as c:
        c.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    admin.dispose()


def migrate(url: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "instance_api.migrate"], env={**os.environ, "DATABASE_URL": url},
                          capture_output=True, text=True)


def run_sql(url: str, sql: str):
    engine = sa.create_engine(url)
    with engine.begin() as c:
        r = c.execute(sa.text(sql))
        value = r.scalar() if r.returns_rows else None
    engine.dispose()
    return value


def test_fresh_db_reaches_head(empty_database_url):
    assert migrate(empty_database_url).returncode == 0
    assert run_sql(empty_database_url, "SELECT to_regclass('design.release') IS NOT NULL")


def test_skips_when_db_is_newer(empty_database_url):  # Điểm soát 1
    """Lùi image sau khi bản mới đã đổi CSDL: image cũ phải lên được."""
    migrate(empty_database_url)
    run_sql(empty_database_url, "UPDATE alembic_version SET version_num = '9999_tuong_lai'")
    r = migrate(empty_database_url)
    assert r.returncode == 0 and "mới hơn" in r.stderr
    assert run_sql(empty_database_url, "SELECT version_num FROM alembic_version") == "9999_tuong_lai"


def test_fails_when_db_unreachable():
    assert migrate("postgresql+psycopg://x:x@127.0.0.1:1/x").returncode != 0


def test_health_says_whether_the_database_is_known(client, engine):
    from fastapi.testclient import TestClient

    from instance_api.main import create_app
    assert client.get("/api/health").json()["database_known"] is True
    with engine.begin() as c:
        now = c.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one()
        c.execute(sa.text("UPDATE alembic_version SET version_num = '9999_tuong_lai'"))
    try:
        with TestClient(create_app(client.app.state.settings)) as c:
            assert c.get("/api/health").json()["database_known"] is False
    finally:
        with engine.begin() as c:
            c.execute(sa.text("UPDATE alembic_version SET version_num = :v"), {"v": now})


def test_previous_app_version_still_runs_on_the_new_tables(empty_database_url):
    """Bản liền trước chỉ biết bảng của 0001, nên các bảng đó phải giữ nguyên từng cột."""
    from alembic import command

    from instance_api.migrate import _config
    columns = ("SELECT string_agg(table_schema || '.' || table_name || '.' || column_name || ' ' || data_type || is_nullable, ',' "
               "ORDER BY 1) FROM information_schema.columns WHERE (table_schema, table_name) IN "
               "(('registry', 'instance_identity'), ('design', 'release'))").replace("ORDER BY 1", "ORDER BY table_name, ordinal_position")
    command.upgrade(_config(empty_database_url), "0001_init")
    before = run_sql(empty_database_url, columns)
    command.upgrade(_config(empty_database_url), "head")
    assert before and run_sql(empty_database_url, columns) == before
    assert run_sql(empty_database_url, "SELECT to_regclass('runtime.tool_call') IS NOT NULL")
