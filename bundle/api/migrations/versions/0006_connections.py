"""Cách vào từng phần mềm nguồn. Khóa được mã hóa bằng khóa nằm ngoài CSDL.

Chỉ thêm, nên phần mềm 0.6.0 vẫn chạy được trên CSDL này.

Revision ID: 0006_connections
"""
from alembic import op

revision = "0006_connections"
down_revision = "0005_people"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE registry.connection (
    system_id text PRIMARY KEY,               -- mã phần mềm trong bản thiết kế
    url text NOT NULL,
    database text NOT NULL,
    login text NOT NULL,
    key_sealed text NOT NULL,                 -- gắn với cả địa chỉ: đổi địa chỉ thì phải nhập lại khóa
    key_set_at timestamptz NOT NULL DEFAULT now(),
    checked_at timestamptz,
    findings jsonb                            -- kết quả lần kiểm tra gần nhất, không chứa dữ liệu của khách
)""")


def downgrade() -> None:
    op.execute("DROP TABLE registry.connection")
