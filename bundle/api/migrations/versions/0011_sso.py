"""Đăng nhập bằng tài khoản công ty.

Chỉ thêm, nên phần mềm 0.18.0 vẫn chạy được trên CSDL này.

Revision ID: 0011_sso
"""
from alembic import op

revision = "0011_sso"
down_revision = "0010_agent"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE registry.sso (
    one boolean PRIMARY KEY DEFAULT true CHECK (one),
    kind text NOT NULL CHECK (kind IN ('google', 'microsoft', 'other')),
    place text NOT NULL,                      -- tên miền (google), mã thư mục (microsoft), địa chỉ bên phát (other)
    client_id text NOT NULL,
    secret_sealed text NOT NULL,              -- mã hóa bằng khóa nằm ngoài CSDL
    origin text NOT NULL,                     -- địa chỉ trang lúc khai; đường quay lại phải đúng như đã đăng ký ở bên kia
    required boolean NOT NULL DEFAULT false,  -- nhân viên chỉ vào được bằng cách này
    set_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE registry.sso_link (
    user_id text PRIMARY KEY REFERENCES registry.account ON DELETE CASCADE,
    subject text NOT NULL UNIQUE,             -- mã của người này ở bên kia, không đổi khi đổi email
    linked_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE registry.login_session ADD COLUMN sso boolean NOT NULL DEFAULT false;
""")


def downgrade() -> None:
    op.execute("ALTER TABLE registry.login_session DROP COLUMN sso")
    op.execute("DROP TABLE registry.sso_link")
    op.execute("DROP TABLE registry.sso")
