"""Câu hỏi với trợ lý thiết kế và đề xuất của nó. Bảng mới, nên Studio 0.15.0 vẫn chạy được trên CSDL này."""
from alembic import op

revision = "0008_assist"
down_revision = "0007_reason"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE design.assist (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES registry.business (id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES identity."user" (id) ON DELETE CASCADE,
            asked_at timestamptz NOT NULL DEFAULT now(),
            question text NOT NULL,
            revision int NOT NULL,
            status text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'done', 'failed')),
            steps jsonb NOT NULL DEFAULT '[]',
            said text,
            proposal jsonb,
            model text,
            cost_vnd numeric(14, 2) NOT NULL DEFAULT 0,
            decided text CHECK (decided IN ('accepted', 'dropped')),
            decided_at timestamptz
        )""")
    op.execute("CREATE INDEX assist_mine ON design.assist (business_id, user_id, asked_at)")
    # Mỗi người một câu một lúc ở mỗi doanh nghiệp: bấm hai lần không tốn tiền hai lần.
    op.execute("CREATE UNIQUE INDEX assist_one_running ON design.assist (business_id, user_id) WHERE status = 'running'")


def downgrade() -> None:
    op.execute("DROP TABLE design.assist")
