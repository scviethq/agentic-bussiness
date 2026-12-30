"""Tài khoản đăng nhập của người trong doanh nghiệp, và mã của họ ở phần mềm nguồn.

Chỉ thêm, nên phần mềm 0.5.0 vẫn chạy được trên CSDL này.

Revision ID: 0005_people
"""
from alembic import op

revision = "0005_people"
down_revision = "0004_config"
branch_labels = None
depends_on = None

TABLES = """
CREATE TABLE registry.account (
    user_id text PRIMARY KEY REFERENCES registry.app_user,
    email text NOT NULL UNIQUE,
    is_admin boolean NOT NULL DEFAULT false,  -- quản lý người dùng và kết nối, không kèm quyền xem số liệu
    password_hash text,
    totp_sealed text,                         -- mã hóa bằng khóa nằm ngoài CSDL; trống là chưa cài bước hai
    totp_step bigint,                         -- mã đã dùng gần nhất, không nhận lại
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE registry.login_session (
    token_hash text PRIMARY KEY,
    user_id text NOT NULL REFERENCES registry.account ON DELETE CASCADE,
    complete boolean NOT NULL,                -- false: mật khẩu đúng rồi, còn thiếu bước hai
    created_at timestamptz NOT NULL,
    last_seen_at timestamptz NOT NULL
);
CREATE INDEX login_session_by_user ON registry.login_session (user_id);
CREATE TABLE registry.password_link (
    token_hash text PRIMARY KEY,
    user_id text NOT NULL REFERENCES registry.account ON DELETE CASCADE,
    expires_at timestamptz NOT NULL,
    used_at timestamptz
);
CREATE TABLE registry.source_user (
    user_id text NOT NULL REFERENCES registry.app_user,
    system_id text NOT NULL,
    source_id text NOT NULL,                  -- mã của người này ở phần mềm đó
    PRIMARY KEY (user_id, system_id)
);
"""


def upgrade() -> None:
    op.execute(TABLES)


def downgrade() -> None:
    for name in ("source_user", "password_link", "login_session", "account"):
        op.execute(f"DROP TABLE registry.{name}")
