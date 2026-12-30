"""Con số và ngày nghỉ doanh nghiệp tự đặt, dữ liệu nạp từ file, lịch đã chạy.

Chỉ thêm, nên phần mềm 0.4.0 vẫn chạy được trên CSDL này.

Revision ID: 0004_config
"""
from alembic import op

revision = "0004_config"
down_revision = "0003_engine"
branch_labels = None
depends_on = None

TABLES = """
CREATE SCHEMA config;
CREATE TABLE config.version (
    no integer PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('params', 'holidays')),
    status text NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting', 'applied', 'rejected')),
    reason text NOT NULL,
    proposed_by text NOT NULL,                -- tài khoản Studio cho tới khi bản chạy có đăng nhập
    proposed_at timestamptz NOT NULL DEFAULT now(),
    effective_at timestamptz,                 -- lúc chờ là ngày người đề nghị chọn, trống là ngay
    decided_by text,                          -- trống mà đã áp dụng là không cần người thứ hai
    decided_at timestamptz,
    decision_note text,
    release_seq integer NOT NULL REFERENCES design.release,
    request_id text UNIQUE,                   -- lệnh gửi lại lần hai không tạo bản thứ hai
    CHECK (status <> 'applied' OR effective_at IS NOT NULL)
);
CREATE TABLE config.param_value (
    version_no integer NOT NULL REFERENCES config.version,
    param text NOT NULL,
    org_unit_id text,                         -- trống là chung cho cả doanh nghiệp
    value jsonb NOT NULL,                     -- null của JSON là dùng lại mức chung hoặc mặc định
    UNIQUE NULLS NOT DISTINCT (version_no, param, org_unit_id)
);
CREATE TABLE config.holiday (
    version_no integer NOT NULL REFERENCES config.version,
    day date NOT NULL,
    name text NOT NULL,
    PRIMARY KEY (version_no, day)
);

CREATE FUNCTION config.keep_version() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'UPDATE' OR OLD.status <> 'waiting'
       OR (NEW.no, NEW.kind, NEW.reason, NEW.proposed_by, NEW.proposed_at, NEW.release_seq, NEW.request_id)
          IS DISTINCT FROM (OLD.no, OLD.kind, OLD.reason, OLD.proposed_by, OLD.proposed_at, OLD.release_seq, OLD.request_id) THEN
        RAISE EXCEPTION 'cấu hình đã ghi thì không sửa hay xóa, hãy tạo lần đổi mới';
    END IF;
    RETURN NEW;
END $$;
CREATE FUNCTION config.keep_value() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'INSERT' OR (SELECT status FROM config.version WHERE no = NEW.version_no) <> 'waiting' THEN
        RAISE EXCEPTION 'cấu hình đã ghi thì không sửa hay xóa, hãy tạo lần đổi mới';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER version_kept BEFORE UPDATE OR DELETE ON config.version FOR EACH ROW EXECUTE FUNCTION config.keep_version();
CREATE TRIGGER param_value_kept BEFORE INSERT OR UPDATE OR DELETE ON config.param_value FOR EACH ROW EXECUTE FUNCTION config.keep_value();
CREATE TRIGGER holiday_kept BEFORE INSERT OR UPDATE OR DELETE ON config.holiday FOR EACH ROW EXECUTE FUNCTION config.keep_value();

CREATE SCHEMA mirror;
CREATE TABLE mirror.load (
    id uuid PRIMARY KEY,
    system_id text NOT NULL,
    entity text NOT NULL,
    status text NOT NULL CHECK (status IN ('checked', 'current', 'old')),
    rows integer NOT NULL,
    totals jsonb NOT NULL,                    -- tổng từng cột tiền, để người nạp so với lần trước
    mapping jsonb NOT NULL,                   -- trường → tên cột trong file
    loaded_by text NOT NULL,
    link text,                                -- mã băm của đường dẫn đã dùng để nạp
    checked_at timestamptz NOT NULL DEFAULT now(),
    loaded_at timestamptz                     -- lúc được nhận làm số đang dùng
);
CREATE UNIQUE INDEX load_current ON mirror.load (system_id, entity) WHERE status = 'current';
CREATE TABLE mirror.row (
    load_id uuid NOT NULL REFERENCES mirror.load ON DELETE CASCADE,
    data jsonb NOT NULL
);
CREATE INDEX row_by_load ON mirror.row (load_id);
CREATE INDEX row_by_data ON mirror.row USING gin (data jsonb_path_ops);
CREATE TABLE registry.upload_link (
    token_hash text PRIMARY KEY,
    system_id text NOT NULL,
    entity text NOT NULL,
    made_by text NOT NULL,
    expires_at timestamptz NOT NULL,
    used_at timestamptz
);

CREATE TABLE runtime.schedule_slot (
    duty_id text NOT NULL,
    org_unit_id text NOT NULL,
    day date NOT NULL,
    planned_at timestamptz NOT NULL,
    run_id uuid REFERENCES runtime.workflow_run,
    skipped_reason text,
    PRIMARY KEY (duty_id, org_unit_id, day)
);
CREATE TABLE runtime.schedule_clock (
    one boolean PRIMARY KEY DEFAULT true CHECK (one),   -- chỉ một dòng
    at timestamptz NOT NULL                             -- lịch đã được xét tới lúc này
);
"""


def upgrade() -> None:
    op.execute(TABLES)


def downgrade() -> None:
    op.execute("DROP TABLE runtime.schedule_clock")
    op.execute("DROP TABLE runtime.schedule_slot")
    op.execute("DROP TABLE registry.upload_link")
    op.execute("DROP SCHEMA mirror CASCADE")
    op.execute("DROP SCHEMA config CASCADE")
