"""One-off: fill the documents table from eval/doc_id_mapping.json and data/processed.

Run: uv run --env-file .env python scripts/backfill_documents.py
Reads files only (no model calls, no re-indexing); safe to run twice.
"""

import json
from pathlib import Path

import psycopg

from ai_learning_project.config import DATABASE_URL, PROCESSED_DIR, PROJECT_ROOT
from ai_learning_project.ingestion.indexer import find_issued_date

SPREADSHEET_SUFFIXES = {".csv", ".xlsx", ".xls"}

mapping = json.loads((PROJECT_ROOT / "eval" / "doc_id_mapping.json").read_text())

rows = []
for file_name, doc_id in mapping.items():
    path = Path(file_name)
    markdown = PROCESSED_DIR / path.stem / "markdown.md"
    issued = find_issued_date(markdown.read_text(encoding="utf-8")) if markdown.exists() else None
    doc_type = "spreadsheet" if path.suffix.lower() in SPREADSHEET_SUFFIXES else "document"
    rows.append((doc_id, path.stem, file_name, doc_type, issued))

with psycopg.connect(DATABASE_URL) as conn, conn.cursor() as cur:
    cur.executemany(
        "INSERT INTO documents (id, name, file_name, doc_type, status, issued) "
        "VALUES (%s, %s, %s, %s, 'done', %s) ON CONFLICT (id) DO NOTHING",
        rows,
    )
    print(f"inserted {cur.rowcount} of {len(rows)} rows")
