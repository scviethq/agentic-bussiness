import os
import subprocess
import sys

import sqlalchemy as sa

ALEMBIC = os.path.join(os.path.dirname(__file__), "..", "alembic.ini")


def migrate(url: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "control.migrate"], capture_output=True, text=True,
                          env={**os.environ, "DATABASE_URL": url, "ALEMBIC_CONFIG": ALEMBIC})


def run_sql(url: str, sql: str):
    engine = sa.create_engine(url)
    with engine.begin() as c:
        r = c.execute(sa.text(sql))
        value = r.scalar() if r.returns_rows else None
    engine.dispose()
    return value


def test_empty_database_reaches_head_and_again_changes_nothing(empty_database_url):
    for _ in range(2):
        r = migrate(empty_database_url)
        assert r.returncode == 0, r.stderr
    assert run_sql(empty_database_url, "SELECT to_regclass('identity.password_link') IS NOT NULL")


def test_older_image_leaves_a_newer_database_alone(empty_database_url):
    """Lùi trung tâm sau khi bản mới đã đổi CSDL: image cũ phải lên được."""
    migrate(empty_database_url)
    run_sql(empty_database_url, "UPDATE alembic_version SET version_num = '9999_tuong_lai'")
    r = migrate(empty_database_url)
    assert r.returncode == 0 and "mới hơn" in r.stderr
    assert run_sql(empty_database_url, "SELECT version_num FROM alembic_version") == "9999_tuong_lai"


def test_fails_when_the_database_is_unreachable():
    assert migrate("postgresql+psycopg://x:x@127.0.0.1:1/x").returncode != 0
