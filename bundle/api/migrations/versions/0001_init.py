"""Định danh bản chạy và bản phát hành đã nhận.

Revision ID: 0001_init
"""
from alembic import op

revision = "0001_init"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS registry")
    op.execute("CREATE SCHEMA IF NOT EXISTS design")
    op.execute(
        """
        CREATE TABLE registry.instance_identity (
            id text PRIMARY KEY,
            business_name text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    # Mỗi database chỉ thuộc về một bản chạy: chặn dòng thứ hai dù khác id.
    op.execute("CREATE UNIQUE INDEX instance_identity_singleton ON registry.instance_identity ((true))")
    op.execute(
        """
        CREATE TABLE design.release (
            seq integer PRIMARY KEY,
            version integer NOT NULL,
            payload jsonb NOT NULL,
            signature text NOT NULL,
            key_id text NOT NULL,
            received_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE design.release")
    op.execute("DROP TABLE registry.instance_identity")
    op.execute("DROP SCHEMA design")
    op.execute("DROP SCHEMA registry")
