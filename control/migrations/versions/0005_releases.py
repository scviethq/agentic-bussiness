"""Phát hành nhiều lần: thêm thao tác release. Hệ thống chưa có tên trong bản nháp nhận tên "Phần mềm chính".

Revision ID: 0005_releases
"""
from alembic import op

revision = "0005_releases"
down_revision = "0004_accounts"
branch_labels = None
depends_on = None

BEFORE = ("provision", "pause", "resume", "upgrade", "restore", "remove", "purge")


def _allow(operations: tuple[str, ...]) -> None:
    names = ", ".join(f"'{o}'" for o in operations)
    op.execute("ALTER TABLE registry.instance DROP CONSTRAINT instance_operation_check, "
               f"ADD CONSTRAINT instance_operation_check CHECK (operation IN ({names}))")


def upgrade() -> None:
    _allow((*BEFORE, "release"))
    # Studio trước 0.4.0 tạo hệ thống không tên, K16 chặn phát hành. Bản đã phát hành thì giữ nguyên.
    op.execute(
        """
        UPDATE design.draft d
        SET revision = revision + 1,
            doc = jsonb_set(doc, '{systems}', (
                SELECT jsonb_object_agg(key, CASE WHEN btrim(value->>'name') = ''
                                             THEN value || '{"name": "Phần mềm chính"}' ELSE value END)
                FROM jsonb_each(doc->'systems')))
        WHERE EXISTS (SELECT 1 FROM jsonb_each(doc->'systems') WHERE btrim(value->>'name') = '')
        """
    )


def downgrade() -> None:
    op.execute("UPDATE registry.instance SET operation = NULL WHERE operation = 'release'")
    _allow(BEFORE)
