"""Làm việc trên trang của doanh nghiệp: ủy quyền duyệt, đánh dấu thông báo đã đọc, nơi giữ số liệu mẫu.

Chỉ thêm, nên phần mềm 0.7.0 vẫn chạy được trên CSDL này.

Revision ID: 0007_work
"""
from adapters.fake import TABLES
from alembic import op

revision = "0007_work"
down_revision = "0006_connections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(TABLES)  # trước đây worker tạo lúc khởi động; trang web đọc trước cả lúc đó
    op.execute("""
CREATE TABLE registry.delegation (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    from_user text NOT NULL REFERENCES registry.app_user,
    to_user text NOT NULL REFERENCES registry.app_user,
    role_id text NOT NULL,
    org_unit_id text NOT NULL,
    first_day date NOT NULL,
    last_day date NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz,                     -- người ủy quyền thu lại sớm
    CHECK (from_user <> to_user AND first_day <= last_day)
);
CREATE INDEX delegation_to ON registry.delegation (to_user) WHERE ended_at IS NULL;
ALTER TABLE runtime.notice ADD COLUMN read_at timestamptz;
CREATE INDEX notice_by_user ON runtime.notice (to_user, created_at DESC);
CREATE INDEX workflow_run_by_requester ON runtime.workflow_run (requester, started_at DESC);
""")


def downgrade() -> None:
    op.execute("DROP INDEX runtime.workflow_run_by_requester")
    op.execute("DROP INDEX runtime.notice_by_user")
    op.execute("ALTER TABLE runtime.notice DROP COLUMN read_at")
    op.execute("DROP TABLE registry.delegation")
