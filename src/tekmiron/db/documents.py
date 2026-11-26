"""Document registry: one row per uploaded document in Postgres."""

from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from tekmiron.config import DATABASE_URL, DEFAULT_ACCESS, DOCUMENT_ACCESS


def _connect() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def locate(original_path: str, uploads: Path) -> Path:
    """Rows hold the path from whichever machine or container ingested them; files always sit at <uploads>/<id>/<file>."""
    p = Path(original_path)
    return uploads / p.parent.name / p.name


def insert(
    doc_id: str,
    name: str,
    file_name: str,
    doc_type: str,
    original_path: str,
    allowed_groups: list[str] | None = None,
):
    with _connect() as conn:
        conn.execute(
            "INSERT INTO documents (id, name, file_name, doc_type, original_path, allowed_groups) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (doc_id, name, file_name, doc_type, original_path, allowed_groups),
        )


def set_status(doc_id: str, status: str, error: str | None = None):
    with _connect() as conn:
        conn.execute(
            "UPDATE documents SET status = %s, error = %s WHERE id = %s",
            (status, error, doc_id),
        )


def set_processing_time(doc_id: str, seconds: float):
    with _connect() as conn:
        conn.execute(
            "UPDATE documents SET processing_s = %s WHERE id = %s", (seconds, doc_id)
        )


def finish(doc_id: str, status: str, error: str | None, seconds: float):
    """Save the time first, so a client that sees the final status also sees the time."""
    set_processing_time(doc_id, seconds)
    set_status(doc_id, status, error)


def get(doc_id: str) -> dict | None:
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM documents WHERE id = %s", (doc_id,)
        ).fetchone()


def get_by_name(name: str) -> dict | None:
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM documents WHERE name = %s", (name,)
        ).fetchone()


def access_for(name: str) -> list[str]:
    """Groups chosen at upload, else the config entry, else the default."""
    row = get_by_name(name)
    return (row or {}).get("allowed_groups") or DOCUMENT_ACCESS.get(name, DEFAULT_ACCESS)


def list_all() -> list[dict]:
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM documents ORDER BY created_at, id"
        ).fetchall()


def delete(doc_id: str):
    with _connect() as conn:
        conn.execute("DELETE FROM documents WHERE id = %s", (doc_id,))
