"""Đưa CSDL của trung tâm lên migration mới nhất của image này. Chạy: python -m control.migrate"""
import os
import sys

import sqlalchemy as sa
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from control.db import alembic_config, run_migrations


def main() -> None:
    url = os.environ["DATABASE_URL"]
    known = {r.revision for r in ScriptDirectory.from_config(alembic_config(url)).walk_revisions()}
    with sa.create_engine(url, poolclass=sa.pool.NullPool).connect() as c:
        current = MigrationContext.configure(c, opts={"version_table_schema": "public"}).get_current_heads()
    if unknown := set(current) - known:
        # Vừa lùi trung tâm: bản mới đã đổi CSDL. Quy định của migration là bản liền trước vẫn chạy được trên đó.
        print(f"CSDL ở phiên bản {', '.join(sorted(unknown))}, mới hơn image này; giữ nguyên CSDL", file=sys.stderr)
        return
    run_migrations(url)


if __name__ == "__main__":
    main()
