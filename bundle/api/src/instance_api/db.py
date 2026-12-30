from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def make_engine(database_url: str) -> sa.Engine:
    return sa.create_engine(database_url, pool_pre_ping=True, hide_parameters=True)  # log không được có dữ liệu khách


def run_migrations(database_url: str) -> None:
    cfg = Config(str(_ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    command.upgrade(cfg, "head")
