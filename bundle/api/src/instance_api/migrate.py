"""Đưa CSDL lên migration mới nhất của image này, rồi dọn chỗ cho Temporal. Chạy: python -m instance_api.migrate"""
import os
import sys

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from instance_api.db import _ALEMBIC_INI


def _config(url: str) -> Config:
    cfg = Config(os.environ.get("ALEMBIC_CONFIG") or str(_ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def unknown_revisions(engine: sa.Engine, cfg: Config) -> set[str]:
    """Phiên bản CSDL đang ở mà image này không có migration tương ứng."""
    known = {r.revision for r in ScriptDirectory.from_config(cfg).walk_revisions()}
    with engine.connect() as c:
        return set(MigrationContext.configure(c, opts={"version_table_schema": "public"}).get_current_heads()) - known


def database_known(engine: sa.Engine, url: str) -> bool:
    return not unknown_revisions(engine, _config(url))


TEMPORAL_ROLES = ("temporal", "temporal_visibility")


def prepare_temporal(url: str, password: str) -> None:
    """Hai phần dữ liệu của Temporal nằm ở hai schema trong chính CSDL này, mỗi phần một role: Temporal không cho khai
    schema, nhưng nó theo search_path của role. Chung CSDL thì một bản sao lưu chứa hồ sơ và luồng ở cùng một thời điểm.

    Lần nào cũng làm lại: sau khi khôi phục, mọi bảng thuộc về `app` nên phải trả chúng về đúng role.
    Bảng đã đúng chủ thì không đụng: đổi chủ phải khóa cả bảng, mà lúc nâng cấp Temporal cũ vẫn đang ghi vào đó.
    """
    engine = sa.create_engine(url, poolclass=sa.pool.NullPool)
    with engine.begin() as c:
        c.execute(sa.text("CREATE EXTENSION IF NOT EXISTS btree_gin"))
        for role in TEMPORAL_ROLES:
            if not c.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}).first():
                c.execute(sa.text(f"CREATE ROLE {role} LOGIN"))
            secret = c.execute(sa.text("SELECT quote_literal(CAST(:p AS text))"), {"p": password}).scalar_one()
            c.exec_driver_sql(f"ALTER ROLE {role} PASSWORD {secret.replace('%', '%%')}")
            c.exec_driver_sql(f"ALTER ROLE {role} SET search_path = {role}, public")
            c.exec_driver_sql(f"CREATE SCHEMA IF NOT EXISTS {role}")
            c.exec_driver_sql(f"ALTER SCHEMA {role} OWNER TO {role}")
            wrong_owner = c.execute(sa.text(
                "WITH me AS (SELECT oid, CAST(rolname AS text)::regnamespace AS home FROM pg_roles WHERE rolname = :r) "
                "SELECT 'TABLE ' || c.oid::regclass FROM pg_class c, me WHERE c.relnamespace = me.home AND c.relkind = 'r' AND c.relowner <> me.oid "
                "UNION ALL SELECT 'FUNCTION ' || p.oid::regprocedure FROM pg_proc p, me WHERE p.pronamespace = me.home AND p.proowner <> me.oid"),
                {"r": role}).scalars().all()
            for thing in wrong_owner:
                c.exec_driver_sql(f"ALTER {thing} OWNER TO {role}")


def main() -> None:
    url = os.environ["DATABASE_URL"]
    _to_head(url)
    if password := os.environ.get("TEMPORAL_DB_PASSWORD"):
        prepare_temporal(url, password)


def _to_head(url: str) -> None:
    cfg = _config(url)
    if unknown := unknown_revisions(sa.create_engine(url, poolclass=sa.pool.NullPool), cfg):
        # Vừa lùi image: bản mới đã đổi CSDL. Quy định của migration là bản liền trước vẫn chạy được trên đó.
        print(f"CSDL ở phiên bản {', '.join(sorted(unknown))}, mới hơn image này; giữ nguyên CSDL", file=sys.stderr)
        return
    command.upgrade(cfg, "head")


if __name__ == "__main__":
    main()
