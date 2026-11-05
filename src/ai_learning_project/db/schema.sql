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
