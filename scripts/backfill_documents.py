"""One-off: fill the documents table from eval/doc_id_mapping.json and data/processed.

Run: uv run --env-file .env python scripts/backfill_documents.py
Reads files only (no model calls, no re-indexing); safe to run twice.

Also keeps the originals: copies data/evaluation/<file> to data/uploads/<id>/<file> and sets
documents.original_path, so GET /v1/documents/{id}/file works. Without --apply it only prints
what it would copy and update.
"""

import json
import shutil
import sys
from pathlib import Path

import psycopg

from ai_learning_project.config import (
    DATABASE_URL,
    PROCESSED_DIR,
    PROJECT_ROOT,
    UPLOADS_DIR,
)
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

apply = "--apply" in sys.argv
with psycopg.connect(DATABASE_URL) as conn:
    for file_name, doc_id in mapping.items():
        source = PROJECT_ROOT / "data" / "evaluation" / file_name
        kept = UPLOADS_DIR / doc_id / file_name
        print(f"{doc_id}: {source.relative_to(PROJECT_ROOT)} ({'found' if source.is_file() else 'MISSING'}) -> {kept.relative_to(PROJECT_ROOT)}")
        if apply and source.is_file():
            kept.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, kept)
            conn.execute(
                "UPDATE documents SET original_path = %s WHERE id = %s AND original_path IS NULL",
                (str(kept), doc_id),
            )
print("applied" if apply else "dry run: nothing copied or updated, add --apply to do it")
