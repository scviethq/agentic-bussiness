import os

import sqlalchemy as sa
from alembic import context

url = context.config.get_main_option("sqlalchemy.url") or os.environ["DATABASE_URL"]


def run_migrations_online() -> None:
    engine = sa.create_engine(url, poolclass=sa.pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, version_table_schema="public")
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations_online()
