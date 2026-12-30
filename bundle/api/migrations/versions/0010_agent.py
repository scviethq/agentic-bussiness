"""Hội thoại với AI, và mọi lần gọi model AI.

Chỉ thêm, nên phần mềm 0.9.0 vẫn chạy được trên CSDL này.

Revision ID: 0010_agent
"""
from alembic import op

revision = "0010_agent"
down_revision = "0009_privacy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE privacy.ai_call (                -- đúng những gì đã gửi đi, ghi trước khi gửi
    id uuid PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    place text NOT NULL,                      -- chat:<hội thoại> hay run:<hồ sơ>
    user_id text,
    world text NOT NULL,
    profile text NOT NULL,
    request jsonb,                            -- từ lần gọi thứ hai ở cùng một nơi thì chỉ có phần thêm vào. Trống là đã quá hạn lưu
    reply jsonb,
    status text NOT NULL DEFAULT 'sent' CHECK (status IN ('sent', 'done', 'failed')),
    error text,
    model text,
    abroad boolean,                           -- đã ra ngoài thật, hay chỉ tới model giả
    tokens jsonb,
    cost_vnd numeric NOT NULL DEFAULT 0,
    found jsonb,                              -- chỗ trông như dữ liệu cá nhân mà lần quét cuối còn thấy
    ended_at timestamptz
);
CREATE INDEX ai_call_at ON privacy.ai_call (at);
CREATE INDEX ai_call_place ON privacy.ai_call (place);
CREATE TABLE registry.ai_setting (
    one boolean PRIMARY KEY DEFAULT true CHECK (one),
    real_on_at timestamptz,                   -- quản trị đã cho AI làm việc trên số liệu thật
    real_on_by text
);

CREATE SCHEMA agent;
CREATE TABLE agent.conversation (
    id uuid PRIMARY KEY,
    user_id text NOT NULL REFERENCES registry.app_user,
    system text NOT NULL,                     -- câu dặn và tool giữ nguyên suốt hội thoại
    tools jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX conversation_user ON agent.conversation (user_id, updated_at DESC);
CREATE TABLE agent.message (                  -- đúng thứ AI đã nhận và đã trả, chỉ có mã thay thế
    conversation_id uuid NOT NULL REFERENCES agent.conversation ON DELETE CASCADE,
    no integer NOT NULL,
    role text NOT NULL,
    content jsonb NOT NULL,
    PRIMARY KEY (conversation_id, no)
);
CREATE TABLE agent.turn (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES agent.conversation ON DELETE CASCADE,
    question text NOT NULL,
    answer text,
    status text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'done', 'failed')),
    error text,
    fake boolean NOT NULL DEFAULT false,
    cost_vnd numeric NOT NULL DEFAULT 0,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    ended_at timestamptz
);
CREATE INDEX turn_conversation ON agent.turn (conversation_id, started_at);
CREATE UNIQUE INDEX turn_one_running ON agent.turn (conversation_id) WHERE status = 'running';
CREATE TABLE agent.step (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    turn_id uuid NOT NULL REFERENCES agent.turn ON DELETE CASCADE,
    at timestamptz NOT NULL DEFAULT clock_timestamp(),
    data jsonb NOT NULL
);
CREATE INDEX step_turn ON agent.step (turn_id);
CREATE TABLE agent.card (                     -- AI đề nghị, người bấm mới chạy
    id uuid PRIMARY KEY,
    turn_id uuid NOT NULL REFERENCES agent.turn ON DELETE CASCADE,
    workflow_id text NOT NULL,
    org_unit_id text NOT NULL,
    data jsonb NOT NULL,                      -- giá trị thật, đúng thứ sẽ gửi
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'confirmed', 'dropped')),
    told boolean NOT NULL DEFAULT false,      -- AI đã được báo người dùng chọn gì
    run_id uuid,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX card_turn ON agent.card (turn_id);
""")


def downgrade() -> None:
    op.execute("DROP SCHEMA agent CASCADE; DROP TABLE registry.ai_setting; DROP TABLE privacy.ai_call")
