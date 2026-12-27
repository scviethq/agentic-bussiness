"""Đưa CSDL lên migration mới nhất của image này. Chạy: python -m instance_api.migrate"""
import os
import sys

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from instance_api.db import _ALEMBIC_INI


def main() -> None:
    url = os.environ["DATABASE_URL"]
    cfg = Config(os.environ.get("ALEMBIC_CONFIG") or str(_ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    known = {r.revision for r in ScriptDirectory.from_config(cfg).walk_revisions()}
    engine = sa.create_engine(url, poolclass=sa.pool.NullPool)
    with engine.connect() as c:
        current = set(MigrationContext.configure(c, opts={"version_table_schema": "public"}).get_current_heads())
    if current - known:
        # Vừa lùi image: bản mới đã đổi CSDL. Quy định của migration là bản liền trước vẫn chạy được trên đó.
        print(f"CSDL ở phiên bản {', '.join(sorted(current))}, mới hơn image này; giữ nguyên CSDL", file=sys.stderr)
        return
    command.upgrade(cfg, "head")


if __name__ == "__main__":
    main()
