"""Nhịp sống của worker, và người giả dùng để chạy thử.

Chỉ thêm, nên phần mềm 0.3.0 vẫn chạy được trên CSDL này.

Revision ID: 0003_engine
"""
from alembic import op

revision = "0003_engine"
down_revision = "0002_runtime"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE runtime.worker_beat (
            one boolean PRIMARY KEY DEFAULT true CHECK (one),   -- chỉ một dòng
            bundle_version text NOT NULL,
            at timestamptz NOT NULL
        )
        """
    )
    op.execute("ALTER TABLE registry.app_user ADD trial boolean NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE registry.app_user DROP trial")
    op.execute("DROP TABLE runtime.worker_beat")
