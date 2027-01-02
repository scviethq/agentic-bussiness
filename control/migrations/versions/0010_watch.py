"""Kết quả lần hỏi thăm gần nhất của từng bản chạy. Chỉ thêm, nên Studio 0.19.0 vẫn chạy được trên CSDL này."""
from alembic import op

revision = "0010_watch"
down_revision = "0009_site"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE registry.watch (
            instance_id uuid PRIMARY KEY REFERENCES registry.instance ON DELETE CASCADE,
            asked_at timestamptz NOT NULL,
            misses integer NOT NULL DEFAULT 0,        -- số lần liền nhau không hỏi được
            partial boolean NOT NULL DEFAULT false,   -- phần mềm cũ chưa tự xét được, chỉ biết còn sống hay không
            problems jsonb NOT NULL DEFAULT '[]',     -- mã vấn đề, con số đi kèm, thấy từ lúc nào
            backup_asked_at timestamptz,
            backup_at timestamptz,                    -- bản sao lưu hằng ngày gần nhất
            told jsonb NOT NULL DEFAULT '[]'          -- các mã đã báo ra ngoài
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE registry.watch")
