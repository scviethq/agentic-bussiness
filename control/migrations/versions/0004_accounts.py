"""Tài khoản riêng cho từng người: mật khẩu, phiên đăng nhập, đường dẫn đặt mật khẩu.

Revision ID: 0004_accounts
"""
from alembic import op

revision = "0004_accounts"
down_revision = "0003_server_proxy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute('UPDATE identity."user" SET email = lower(email)')
    op.execute(
        """
        ALTER TABLE identity."user"
            ADD password_hash text,
            ADD is_admin bool NOT NULL DEFAULT false,
            ADD created_at timestamptz NOT NULL DEFAULT now(),
            ADD CONSTRAINT user_email_lower CHECK (email = lower(email))
        """
    )
    # Token chỉ lưu dạng SHA-256: lộ database thì không ai dùng được phiên hay đường dẫn nào.
    op.execute(
        """
        CREATE TABLE identity.session (
            token_hash text PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES identity."user"(id) ON DELETE CASCADE,
            created_at timestamptz NOT NULL,
            last_seen_at timestamptz NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX ON identity.session (user_id)")
    op.execute(
        """
        CREATE TABLE identity.password_link (
            token_hash text PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES identity."user"(id) ON DELETE CASCADE,
            expires_at timestamptz NOT NULL,
            used_at timestamptz
        )
        """
    )
    op.execute("CREATE INDEX ON identity.password_link (user_id)")


def downgrade() -> None:
    op.execute("DROP TABLE identity.password_link")
    op.execute("DROP TABLE identity.session")
    op.execute('ALTER TABLE identity."user" DROP CONSTRAINT user_email_lower, DROP password_hash, DROP is_admin, '
               "DROP created_at")
