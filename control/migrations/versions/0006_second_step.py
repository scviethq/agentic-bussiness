"""Xác thực hai bước cho tài khoản Studio.

Chỉ thêm, nên Studio 0.6.0 vẫn chạy được trên CSDL này: phiên chưa qua bước hai thì bản cũ xem như phiên thường, nên lùi
phiên bản xong hãy xóa bảng phiên.
"""
from alembic import op

revision = "0006_second_step"
down_revision = "0005_releases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute('ALTER TABLE identity."user" ADD totp_sealed text, ADD totp_step bigint')
    op.execute("ALTER TABLE identity.session ADD complete boolean NOT NULL DEFAULT true")


def downgrade() -> None:
    op.execute("ALTER TABLE identity.session DROP complete")
    op.execute('ALTER TABLE identity."user" DROP totp_sealed, DROP totp_step')
