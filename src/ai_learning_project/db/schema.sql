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

-- One row per answered turn, exactly as the user saw it, citations included.
-- The agent's own memory is in LangGraph's checkpoint tables.
CREATE TABLE IF NOT EXISTS chat_turns (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    thread_id  text NOT NULL,
    question   text NOT NULL,
    answer     text NOT NULL,
    sources    jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS chat_turns_thread_id ON chat_turns (thread_id, id);
