import copy
import json
import os
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa

from instance_api.db import run_migrations

ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL", "postgresql+psycopg://dev:dev@localhost:55433/postgres")
EXAMPLES = Path(__file__).resolve().parents[3] / "schemas" / "blueprint" / "v1" / "examples"
PEOPLE = {
    "u_sale": ("Lan", "role_sales_rep", "ou_trade_sales"),
    "u_admin": ("Hoa", "role_sales_admin", "ou_trade_sales"),
    "u_head": ("Bình", "role_dept_head", "ou_trade_sales"),
    "u_head_eng": ("Sơn", "role_dept_head", "ou_mfg_eng"),
    "u_director": ("Minh", "role_company_director", "ou_trade"),
    "u_director_mfg": ("Tùng", "role_company_director", "ou_mfg"),
    "u_accountant": ("Thu", "role_chief_accountant", "ou_trade"),
    "u_owner": ("Phát", "role_group_leader", "ou_group"),
}


@pytest.fixture(scope="session")
def admin():
    e = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    yield e
    e.dispose()


@pytest.fixture(scope="session")
def template(admin):
    """CSDL mẫu đã migrate; mỗi test chép ra một bản riêng."""
    name = f"test_engine_tpl_{uuid.uuid4().hex[:10]}"
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    run_migrations(ADMIN_URL.rsplit("/", 1)[0] + f"/{name}")
    yield name
    with admin.connect() as c:
        c.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture
def database_url(admin, template):
    name = f"test_engine_{uuid.uuid4().hex[:12]}"
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}" TEMPLATE "{template}"'))
    yield ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"
    with admin.connect() as c:
        c.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture
def engine(database_url):
    e = sa.create_engine(database_url)
    yield e
    e.dispose()


@pytest.fixture(scope="session")
def _example():
    return json.loads((EXAMPLES / "minh-phat.json").read_text(encoding="utf-8"))


@pytest.fixture
def minh_phat(_example):
    return copy.deepcopy(_example)


@pytest.fixture
def publish(engine):
    """Đưa một bản phát hành vào CSDL bản chạy, như thể trung tâm vừa gửi. Trả số thứ tự."""

    def put(doc: dict) -> int:
        with engine.begin() as c:
            return c.execute(sa.text(
                "INSERT INTO design.release (seq, version, payload, signature, key_id) SELECT coalesce(max(seq), 0) + 1, coalesce(max(seq), 0) + 1, "
                "CAST(:p AS jsonb), 'x', 'x' FROM design.release RETURNING seq"), {"p": json.dumps({"blueprint": doc}, ensure_ascii=False)}).scalar_one()

    return put


@pytest.fixture
def staff(engine):
    with engine.begin() as c:
        for uid, (name, role, unit) in PEOPLE.items():
            c.execute(sa.text("INSERT INTO registry.app_user (id, name) VALUES (:u, :n)"), {"u": uid, "n": name})
            c.execute(sa.text("INSERT INTO registry.user_role VALUES (:u, :r, :o)"), {"u": uid, "r": role, "o": unit})
    return PEOPLE


@pytest.fixture
def program(minh_phat):
    from core.catalog import load_catalog
    from core.compiler import compile_blueprint

    return compile_blueprint(minh_phat, load_catalog())
