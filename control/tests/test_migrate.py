import os
import subprocess
import sys

import sqlalchemy as sa

from control.db import run_migrations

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


def test_unnamed_systems_get_a_name(empty_database_url):
    """Bản nháp tạo trước 0.4.0 có hệ thống chưa có tên, K16 chặn. Bản đã phát hành thì không ai được sửa."""
    run_migrations(empty_database_url, "0004_accounts")
    doc = '{"systems": {"sys_1": {"no": 1, "name": ""}, "sys_2": {"no": 2, "name": "Kho"}}, "roles": {}}'
    run_sql(empty_database_url, f"""
        INSERT INTO registry.business (id, slug, name) VALUES ('00000000-0000-0000-0000-000000000001', 'a', 'A');
        INSERT INTO registry.business (id, slug, name) VALUES ('00000000-0000-0000-0000-000000000002', 'b', 'B');
        INSERT INTO design.draft (business_id, doc, schema_version, revision, removed) VALUES
            ('00000000-0000-0000-0000-000000000001', '{doc}', '1.3', 4, '[]'),
            ('00000000-0000-0000-0000-000000000002', '{doc.replace('"name": ""', '"name": "Bán hàng"')}', '1.3', 2, '[]');
        INSERT INTO design.release (id, business_id, version, doc, schema_version, content_hash, draft_revision, created_by)
            VALUES (gen_random_uuid(), '00000000-0000-0000-0000-000000000001', 1, '{doc}', '1.3', 'x', 4, 'a')""")
    run_migrations(empty_database_url)
    ask = lambda table: run_sql(empty_database_url, f"SELECT jsonb_agg(jsonb_build_array(revision, doc->'systems'->'sys_1'->>'name', "
                                f"doc->'systems'->'sys_2'->>'name') ORDER BY revision) FROM {table}")
    assert ask("design.draft") == [[2, "Bán hàng", "Kho"], [5, "Phần mềm chính", "Kho"]]
    assert ask("(SELECT draft_revision AS revision, doc FROM design.release) r") == [[4, "", "Kho"]]
