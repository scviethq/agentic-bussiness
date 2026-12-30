"""Công tắc cho phép ghi vào phần mềm nguồn, tắt sẵn.

Chỉ thêm, nên phần mềm 0.8.1 vẫn chạy được trên CSDL này.

Revision ID: 0008_write_switch
"""
from alembic import op

revision = "0008_write_switch"
down_revision = "0007_work"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE registry.connection ADD COLUMN write_on_at timestamptz")  # trống là đang tắt
    op.execute("ALTER TABLE registry.connection ADD COLUMN write_on_by text REFERENCES registry.app_user")


def downgrade() -> None:
    op.execute("ALTER TABLE registry.connection DROP COLUMN write_on_by, DROP COLUMN write_on_at")
