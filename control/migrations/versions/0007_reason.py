"""Vì sao dùng lại một bản cũ. Cột trống được, nên Studio 0.12.0 vẫn chạy được trên CSDL này."""
from alembic import op

revision = "0007_reason"
down_revision = "0006_second_step"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE design.deployment ADD reason text")


def downgrade() -> None:
    op.execute("ALTER TABLE design.deployment DROP reason")
