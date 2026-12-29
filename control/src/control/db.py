import os
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session, sessionmaker

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def make_engine(database_url: str) -> sa.Engine:
    # Lỗi của SQLAlchemy in kèm giá trị của câu lệnh, trong đó có mật khẩu đã băm; lỗi thì đi vào log.
    return sa.create_engine(database_url, pool_pre_ping=True, hide_parameters=True)


def make_session_factory(engine: sa.Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def alembic_config(database_url: str) -> Config:
    """Trong image, mã nằm ở site-packages còn migration nằm ở /app, nên image chỉ đường bằng ALEMBIC_CONFIG."""
    cfg = Config(os.environ.get("ALEMBIC_CONFIG") or str(_ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return cfg


def run_migrations(database_url: str, revision: str = "head") -> None:
    command.upgrade(alembic_config(database_url), revision)
