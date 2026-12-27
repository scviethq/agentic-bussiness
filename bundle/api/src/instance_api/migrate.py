"""Đưa CSDL lên migration mới nhất của image này. Chạy: python -m instance_api.migrate"""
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


def main() -> None:
    url = os.environ["DATABASE_URL"]
    cfg = _config(url)
    if unknown := unknown_revisions(sa.create_engine(url, poolclass=sa.pool.NullPool), cfg):
        # Vừa lùi image: bản mới đã đổi CSDL. Quy định của migration là bản liền trước vẫn chạy được trên đó.
        print(f"CSDL ở phiên bản {', '.join(sorted(unknown))}, mới hơn image này; giữ nguyên CSDL", file=sys.stderr)
        return
    command.upgrade(cfg, "head")


if __name__ == "__main__":
    main()
