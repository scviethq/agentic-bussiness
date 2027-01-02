"""Server của khách: trạm trên đó tự hỏi Studio có việc gì. Studio 0.18.0 vẫn chạy được trên CSDL này, miễn là chưa có
doanh nghiệp nào đặt ở server của khách."""
from alembic import op

revision = "0009_site"
down_revision = "0008_assist"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE registry.server
            DROP CONSTRAINT server_driver_check,
            ADD CONSTRAINT server_driver_check CHECK (driver IN ('local', 'coolify', 'site')),
            ADD address text,
            ADD join_hash text UNIQUE,
            ADD join_expires_at timestamptz,
            ADD token_hash text UNIQUE,
            ADD seen_at timestamptz,
            ADD agent jsonb NOT NULL DEFAULT '{}',
            ADD CONSTRAINT server_site_address CHECK (driver <> 'site' OR address IS NOT NULL)""")
    op.execute("""
        CREATE TABLE registry.errand (
            id uuid PRIMARY KEY,
            server_key text NOT NULL REFERENCES registry.server (key) ON DELETE CASCADE,
            signed jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            taken_at timestamptz,
            beat_at timestamptz,
            done_at timestamptz,
            result jsonb
        )""")
    op.execute("CREATE INDEX errand_waiting ON registry.errand (server_key, created_at) WHERE taken_at IS NULL")


def downgrade() -> None:
    op.execute("DROP TABLE registry.errand")
    op.execute("DELETE FROM registry.server WHERE driver = 'site'")
    op.execute("""
        ALTER TABLE registry.server
            DROP CONSTRAINT server_site_address, DROP CONSTRAINT server_driver_check,
            ADD CONSTRAINT server_driver_check CHECK (driver IN ('local', 'coolify')),
            DROP address, DROP join_hash, DROP join_expires_at, DROP token_hash, DROP seen_at, DROP agent""")
