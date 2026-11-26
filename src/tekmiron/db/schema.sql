CREATE TABLE IF NOT EXISTS documents (
    id            text PRIMARY KEY,
    name          text NOT NULL UNIQUE,
    file_name     text NOT NULL,
    doc_type      text NOT NULL CHECK (doc_type IN ('document', 'spreadsheet')),
    status        text NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued', 'processing', 'done', 'failed')),
    error         text,
    issued        text,
    original_path text,
    created_at    timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE documents ADD COLUMN IF NOT EXISTS allowed_groups text[];
ALTER TABLE documents ADD COLUMN IF NOT EXISTS processing_s real;

-- One row per answered turn, exactly as the user saw it, citations included.
-- The agent's own memory is in LangGraph's checkpoint tables.
CREATE TABLE IF NOT EXISTS chat_turns (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    text,
    thread_id  text NOT NULL,
    question   text NOT NULL,
    answer     text NOT NULL,
    sources    jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Turns saved before per-user chats have no owner and are no longer listed.
ALTER TABLE chat_turns ADD COLUMN IF NOT EXISTS user_id text;
CREATE INDEX IF NOT EXISTS chat_turns_user_thread ON chat_turns (user_id, thread_id, id);
-- Metrics and search rounds per turn, so a reopened chat can still show Technical details.
-- Older rows have NULL: the UI falls back to "this session only" for them.
ALTER TABLE chat_turns ADD COLUMN IF NOT EXISTS metrics jsonb;
ALTER TABLE chat_turns ADD COLUMN IF NOT EXISTS rounds jsonb;

CREATE TABLE IF NOT EXISTS audit_log (
    id            bigserial PRIMARY KEY,
    user_id       text NOT NULL,
    username      text NOT NULL,
    action        text NOT NULL CHECK (action IN ('upload', 'delete')),
    document_id   text NOT NULL,
    document_name text NOT NULL,
    allowed_groups text[],
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS audit_log_created_at ON audit_log (created_at);

-- One row of metrics per attempted chat turn (answered or not). No question or answer text;
-- rounds keep the agent's search queries and unsupported the flagged answer sentences.
CREATE TABLE IF NOT EXISTS turn_log (
    id             bigserial PRIMARY KEY,
    user_id        text NOT NULL,
    thread_id      text NOT NULL,
    groups         text[],
    status         text NOT NULL CHECK (status IN
                   ('answered', 'abstained', 'declined', 'validation_failed', 'error', 'cancelled')),
    error_type     text,
    error_detail   text,
    latency_s      real,
    first_status_s real,
    first_token_s  real,
    cost_usd       real,
    tokens         jsonb,
    search_calls   int,
    rounds         jsonb,
    agent_model    text,
    prompt_version text,
    unsupported    jsonb,
    created_at     timestamptz NOT NULL DEFAULT now()
);
-- The LangSmith trace of the turn; the table was created without it.
ALTER TABLE turn_log ADD COLUMN IF NOT EXISTS trace_id uuid;
CREATE INDEX IF NOT EXISTS turn_log_created_at ON turn_log (created_at);
CREATE INDEX IF NOT EXISTS turn_log_status_created_at ON turn_log (status, created_at);
