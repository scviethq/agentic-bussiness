"""Người dùng, hồ sơ đang chạy, việc giao cho người, lệnh gọi tool, sự kiện, nhật ký.

Chỉ thêm bảng mới, không đụng bảng của 0001: khi lùi bản, phần mềm cũ vẫn chạy được trên CSDL này.

Revision ID: 0002_runtime
"""
from alembic import op

revision = "0002_runtime"
down_revision = "0001_init"
branch_labels = None
depends_on = None

TABLES = """
CREATE TABLE registry.app_user (
    id text PRIMARY KEY,
    name text NOT NULL,
    active boolean NOT NULL DEFAULT true
);
CREATE TABLE registry.user_role (
    user_id text NOT NULL REFERENCES registry.app_user,
    role_id text NOT NULL,
    org_unit_id text NOT NULL,
    PRIMARY KEY (user_id, role_id, org_unit_id)
);
CREATE INDEX user_role_by_role ON registry.user_role (role_id, org_unit_id);

CREATE SCHEMA runtime;
CREATE TABLE runtime.workflow_run (
    id uuid PRIMARY KEY,
    request_id text NOT NULL UNIQUE,          -- mã của lần bấm nút: bấm hai lần vẫn là một hồ sơ
    workflow_id text NOT NULL,
    release_seq integer NOT NULL REFERENCES design.release,
    org_unit_id text NOT NULL,
    requester text NOT NULL REFERENCES registry.app_user,
    input jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('starting', 'running', 'exception', 'done', 'stopped', 'cancelled')),
    reason text,                              -- vì sao đang kẹt, hoặc vì sao đã hủy
    cancel_by text,                           -- người đã bấm hủy; luồng sẽ dừng ở chỗ an toàn gần nhất
    cancel_reason text,
    cancel_sent_at timestamptz,               -- Temporal đã nhận lời báo hủy
    started_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz
);
CREATE INDEX workflow_run_open ON runtime.workflow_run (status) WHERE ended_at IS NULL;

CREATE TABLE runtime.task (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES runtime.workflow_run,
    step text NOT NULL,
    visit integer NOT NULL,
    attempt integer NOT NULL,
    kind text NOT NULL CHECK (kind IN ('human', 'undo', 'stuck')),
    role_id text NOT NULL,
    at text NOT NULL,
    org_unit_id text NOT NULL,
    fields jsonb NOT NULL,
    note text,
    due_at timestamptz,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done', 'expired', 'cancelled')),
    done_by text,
    data jsonb,
    seen_at timestamptz,                      -- luồng đã nhận kết quả
    sent_at timestamptz,                      -- Temporal đã nhận lời nhắc, không cần nhắc lại
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX task_open ON runtime.task (role_id, org_unit_id) WHERE status = 'open';
CREATE INDEX task_unseen ON runtime.task (id) WHERE status <> 'open' AND seen_at IS NULL;

CREATE TABLE runtime.approval (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES runtime.workflow_run,
    step text NOT NULL,
    visit integer NOT NULL,
    attempt integer NOT NULL,
    rule_id text,                             -- quy tắc cứng đã đòi duyệt; trống là bước duyệt trong luồng
    input_hash text,                          -- mã băm của các số liệu quy tắc đó đã xét
    command jsonb,
    facts jsonb,
    levels jsonb NOT NULL,
    level integer NOT NULL DEFAULT 0,
    requested_by text NOT NULL,
    due_at timestamptz NOT NULL,
    status text NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'approved', 'rejected', 'expired', 'returned', 'cancelled')),
    decisions jsonb NOT NULL DEFAULT '[]',
    can_return boolean NOT NULL DEFAULT false,
    seen_at timestamptz,
    sent_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run_id, step, visit, attempt, rule_id, input_hash)
);

CREATE TABLE runtime.tool_call (
    key text PRIMARY KEY,
    run_id uuid REFERENCES runtime.workflow_run,
    step text,
    visit integer,
    tool text NOT NULL,
    module_instance_id text NOT NULL,
    acting_user text,                         -- trống là hệ thống
    args jsonb NOT NULL,
    args_hash text NOT NULL,
    status text NOT NULL CHECK (status IN ('started', 'done', 'blocked', 'unknown')),
    wrote boolean NOT NULL DEFAULT false,
    result jsonb,
    started_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz
);
CREATE INDEX tool_call_by_run ON runtime.tool_call (run_id);

CREATE TABLE runtime.event (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_key text NOT NULL,                 -- mã do bên phát đặt: nhận trùng thì bỏ qua
    name text NOT NULL,
    module_instance_id text NOT NULL,
    payload jsonb NOT NULL,
    at timestamptz NOT NULL,
    received_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (module_instance_id, name, source_key)
);
CREATE INDEX event_by_name ON runtime.event (name, module_instance_id, at);
CREATE TABLE runtime.event_wait (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES runtime.workflow_run,
    step text NOT NULL,
    visit integer NOT NULL,
    attempt integer NOT NULL,
    name text NOT NULL,
    module_instance_id text NOT NULL,
    match jsonb NOT NULL,
    event_id uuid REFERENCES runtime.event,
    sent_at timestamptz,
    seen_at timestamptz                       -- luồng đã nhận sự kiện, hoặc thôi chờ
);
CREATE INDEX event_wait_open ON runtime.event_wait (name, module_instance_id) WHERE seen_at IS NULL;

CREATE TABLE runtime.notice (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES runtime.workflow_run,
    to_user text,
    to_customer text,
    text text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((to_user IS NULL) <> (to_customer IS NULL))
);

CREATE TABLE runtime.trace_step (
    id bigserial PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES runtime.workflow_run,
    at timestamptz NOT NULL DEFAULT clock_timestamp(),
    step text,
    visit integer,
    kind text NOT NULL,
    data jsonb NOT NULL
);
CREATE INDEX trace_step_by_run ON runtime.trace_step (run_id, id);

CREATE SCHEMA audit;
CREATE TABLE audit.entry (
    id bigserial PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor text NOT NULL,
    action text NOT NULL,
    data jsonb NOT NULL
);
CREATE FUNCTION audit.refuse() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit.entry chỉ được thêm, không sửa hay xóa';
END $$;
CREATE TRIGGER entry_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON audit.entry
    FOR EACH STATEMENT EXECUTE FUNCTION audit.refuse();
"""


def upgrade() -> None:
    op.execute(TABLES)


def downgrade() -> None:
    op.execute("DROP SCHEMA audit CASCADE")
    op.execute("DROP SCHEMA runtime CASCADE")
    op.execute("DROP TABLE registry.user_role")
    op.execute("DROP TABLE registry.app_user")
