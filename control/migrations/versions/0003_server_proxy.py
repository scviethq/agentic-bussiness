"""Traefik đón khách trên mỗi server Coolify. Trống là dùng proxy của chính Coolify.

Revision ID: 0003_server_proxy
"""
from alembic import op

revision = "0003_server_proxy"
down_revision = "0002_operations_and_servers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE registry.server ADD proxy_network text, ADD proxy_entrypoint text, "
               "ADD proxy_cert_resolver text")


def downgrade() -> None:
    op.execute("ALTER TABLE registry.server DROP proxy_network, DROP proxy_entrypoint, DROP proxy_cert_resolver")
