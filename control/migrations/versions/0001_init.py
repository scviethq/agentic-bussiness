"""Sổ đăng ký business, danh mục, bản nháp, bản phát hành, người dùng, nhật ký.

Revision ID: 0001_init
"""
from alembic import op

revision = "0001_init"
down_revision = None
branch_labels = None
depends_on = None

STATUSES = ("draft", "provisioning", "running", "upgrading", "paused", "removed", "error")

BUSINESS_TYPES = [
    ("mfg_mass", "Sản xuất hàng loạt"),
    ("mfg_make_to_order", "Sản xuất theo đơn hàng"),
    ("mfg_assembly", "Lắp ráp, gia công"),
    ("wholesale", "Bán buôn"),
    ("retail", "Bán lẻ"),
    ("ecommerce", "Thương mại điện tử"),
    ("import_export", "Xuất nhập khẩu"),
    ("services_project", "Dịch vụ theo dự án"),
    ("services_recurring", "Dịch vụ định kỳ"),
    ("warranty_repair", "Bảo hành, sửa chữa"),
    ("logistics", "Vận tải"),
]

MODULE_TYPES = [
    ("crm", "CRM", "Khách hàng & CRM"),
    ("sales", "BAN", "Bán hàng"),
    ("purchasing", "MUA", "Mua hàng"),
    ("inventory", "KHO", "Kho"),
    ("manufacturing", "SX", "Sản xuất"),
    ("warranty", "BHS", "Bảo hành & sửa chữa"),
    ("projects", "DA", "Dự án & dịch vụ"),
    ("accounting", "KT", "Kế toán"),
    ("hr", "NS", "Nhân sự"),
    ("assets", "TS", "Tài sản"),
]


def _q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def upgrade() -> None:
    for schema in ("registry", "catalog", "design", "identity", "audit"):
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")

    op.execute(
        """
        CREATE FUNCTION audit.forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Bảng % chỉ ghi thêm, không sửa hay xóa', TG_TABLE_SCHEMA || '.' || TG_TABLE_NAME;
        END $$
        """
    )

    op.execute("CREATE TABLE catalog.business_type (key text PRIMARY KEY, label text NOT NULL, sort int NOT NULL)")
    op.execute(
        "CREATE TABLE catalog.module_type (key text PRIMARY KEY, code_prefix text NOT NULL UNIQUE, "
        "label text NOT NULL, sort int NOT NULL)"
    )
    op.execute(
        "INSERT INTO catalog.business_type (key, label, sort) VALUES "
        + ", ".join(f"({_q(k)}, {_q(lbl)}, {i})" for i, (k, lbl) in enumerate(BUSINESS_TYPES, 1))
    )
    op.execute(
        "INSERT INTO catalog.module_type (key, code_prefix, label, sort) VALUES "
        + ", ".join(f"({_q(k)}, {_q(p)}, {_q(lbl)}, {i})" for i, (k, p, lbl) in enumerate(MODULE_TYPES, 1))
    )

    op.execute(
        """
        CREATE TABLE registry.business (
            id uuid PRIMARY KEY,
            slug text NOT NULL,
            name text NOT NULL,
            admin_email text,
            release_version int NOT NULL DEFAULT 0,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT business_slug_key UNIQUE (slug)
        )
        """
    )
    op.execute(
        f"""
        CREATE TABLE registry.instance (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES registry.business(id),
            environment text NOT NULL CHECK (environment IN ('live', 'test')),
            status text NOT NULL CHECK (status IN ({", ".join(_q(s) for s in STATUSES)})),
            status_reason text,
            driver text NOT NULL,
            port int UNIQUE,
            url text,
            bundle_version text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (business_id, environment)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE design.draft (
            business_id uuid PRIMARY KEY REFERENCES registry.business(id),
            doc jsonb NOT NULL,
            schema_version text NOT NULL,
            revision int NOT NULL,
            template_key text,
            template_version text,
            removed jsonb NOT NULL DEFAULT '[]',
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE design.release (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            business_id uuid NOT NULL REFERENCES registry.business(id),
            version int NOT NULL,
            doc jsonb NOT NULL,
            schema_version text NOT NULL,
            content_hash text NOT NULL,
            draft_revision int NOT NULL,
            template_key text,
            template_version text,
            created_by text NOT NULL,
            approved_by text,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (business_id, version)
        )
        """
    )
    op.execute(
        "CREATE TRIGGER release_append_only BEFORE UPDATE OR DELETE ON design.release "
        "FOR EACH ROW EXECUTE FUNCTION audit.forbid_change()"
    )
    op.execute(
        """
        CREATE TABLE design.deployment (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            instance_id uuid NOT NULL REFERENCES registry.instance(id),
            release_id uuid NOT NULL REFERENCES design.release(id),
            seq int NOT NULL,
            payload jsonb NOT NULL,
            signature text,
            key_id text,
            result text,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (instance_id, seq)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE identity."user" (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            email text NOT NULL UNIQUE,
            name text NOT NULL DEFAULT '',
            active bool NOT NULL DEFAULT true
        )
        """
    )
    op.execute(
        """
        CREATE TABLE identity.business_member (
            user_id uuid NOT NULL REFERENCES identity."user"(id),
            business_id uuid NOT NULL REFERENCES registry.business(id),
            can_edit bool NOT NULL DEFAULT false,
            can_publish bool NOT NULL DEFAULT false,
            can_operate bool NOT NULL DEFAULT false,
            PRIMARY KEY (user_id, business_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE audit.entry (
            id bigserial PRIMARY KEY,
            at timestamptz NOT NULL DEFAULT now(),
            actor text NOT NULL,
            action text NOT NULL,
            business_id uuid,
            data jsonb NOT NULL DEFAULT '{}'
        )
        """
    )
    op.execute(
        "CREATE TRIGGER entry_append_only BEFORE UPDATE OR DELETE ON audit.entry "
        "FOR EACH ROW EXECUTE FUNCTION audit.forbid_change()"
    )


def downgrade() -> None:
    for schema in ("audit", "identity", "design", "registry", "catalog"):
        op.execute(f"DROP SCHEMA {schema} CASCADE")
