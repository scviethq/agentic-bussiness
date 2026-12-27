"""Danh sách server; mỗi bản chạy ghi thao tác đang làm.

Revision ID: 0002_operations_and_servers
"""
from alembic import op

revision = "0002_operations_and_servers"
down_revision = "0001_init"
branch_labels = None
depends_on = None

OPERATIONS = ("provision", "pause", "resume", "upgrade", "restore", "remove", "purge")


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE registry.server (
            key text PRIMARY KEY,
            name text NOT NULL,
            driver text NOT NULL CHECK (driver IN ('local', 'coolify')),
            country char(2) NOT NULL,
            base_domain text,
            image_prefix text NOT NULL,
            coolify_url text,
            coolify_server_uuid text,
            coolify_project_uuid text,
            coolify_environment text
        )
        """
    )
    op.execute("INSERT INTO registry.server (key, name, driver, country, image_prefix) "
               "VALUES ('local', 'Máy này', 'local', 'VN', 'agentic')")
    names = ", ".join(f"'{o}'" for o in OPERATIONS)
    op.execute(
        f"""
        ALTER TABLE registry.instance
            ADD server_key text NOT NULL DEFAULT 'local' REFERENCES registry.server(key),
            ADD operation text CHECK (operation IN ({names})),
            ADD operation_args jsonb NOT NULL DEFAULT '{{}}',
            ADD removed_at timestamptz,
            ADD purged_at timestamptz,
            DROP driver
        """
    )
    op.execute("ALTER TABLE registry.instance ALTER server_key DROP DEFAULT")
    op.execute("UPDATE registry.instance SET operation = 'provision' WHERE status = 'provisioning'")


def downgrade() -> None:
    op.execute("ALTER TABLE registry.instance ADD driver text NOT NULL DEFAULT 'local', DROP server_key, "
               "DROP operation, DROP operation_args, DROP removed_at, DROP purged_at")
    op.execute("ALTER TABLE registry.instance ALTER driver DROP DEFAULT")
    op.execute("DROP TABLE registry.server")
