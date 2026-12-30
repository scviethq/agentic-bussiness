"""Từ điển dữ liệu cá nhân, và nhật ký những gì đã gửi cho AI.

Chỉ thêm, nên phần mềm 0.9.0 vẫn chạy được trên CSDL này.

Revision ID: 0009_privacy
"""
from alembic import op

revision = "0009_privacy"
down_revision = "0008_write_switch"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE SCHEMA privacy;
CREATE TABLE privacy.subject (
    code text PRIMARY KEY,
    kind text NOT NULL,
    world text NOT NULL,                      -- real hay sample: người của số liệu mẫu không lẫn với người thật
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE privacy.link (                   -- người này ở phần mềm nguồn là ai
    world text NOT NULL,
    system_id text NOT NULL,
    kind text NOT NULL,
    source_id text NOT NULL,
    code text NOT NULL REFERENCES privacy.subject ON DELETE CASCADE,
    PRIMARY KEY (world, system_id, kind, source_id)
);
CREATE INDEX link_code ON privacy.link (code);
CREATE TABLE privacy.entry (
    code text NOT NULL REFERENCES privacy.subject ON DELETE CASCADE,
    part text NOT NULL,
    lookup text NOT NULL,                     -- HMAC của giá trị đã chuẩn hóa, để tra xuôi mà không phải mở khóa
    sealed text NOT NULL,
    seen_at timestamptz NOT NULL DEFAULT clock_timestamp(),  -- giá trị mới nhất là giá trị đang dùng, giá trị cũ để nhận ra trong văn bản
    PRIMARY KEY (code, part, lookup)
);
CREATE INDEX entry_lookup ON privacy.entry (lookup);
CREATE TABLE privacy.shown (                  -- mã nào đã xuất hiện trong hội thoại hay hồ sơ nào: chỉ những mã đó được dịch lại ở đó
    place text NOT NULL,
    code text NOT NULL REFERENCES privacy.subject ON DELETE CASCADE,
    PRIMARY KEY (place, code)
);
CREATE TABLE privacy.reveal_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    user_id text,                             -- trống là luồng dịch lại để gọi tool
    place text NOT NULL,
    codes text[] NOT NULL
);
CREATE TRIGGER reveal_log_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON privacy.reveal_log
    FOR EACH STATEMENT EXECUTE FUNCTION audit.refuse();
""")


def downgrade() -> None:
    op.execute("DROP SCHEMA privacy CASCADE")
