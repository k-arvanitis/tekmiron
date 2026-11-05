"""Document registry: one row per uploaded document in Postgres."""

import psycopg
from psycopg.rows import dict_row

from ai_learning_project.config import DATABASE_URL


def _connect() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def insert(doc_id: str, name: str, file_name: str, doc_type: str, original_path: str):
    with _connect() as conn:
        conn.execute(
            "INSERT INTO documents (id, name, file_name, doc_type, original_path) "
            "VALUES (%s, %s, %s, %s, %s)",
            (doc_id, name, file_name, doc_type, original_path),
        )


def set_status(doc_id: str, status: str, error: str | None = None):
    with _connect() as conn:
        conn.execute(
            "UPDATE documents SET status = %s, error = %s WHERE id = %s",
            (status, error, doc_id),
        )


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


def list_all() -> list[dict]:
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM documents ORDER BY created_at, id"
        ).fetchall()


def delete(doc_id: str):
    with _connect() as conn:
        conn.execute("DELETE FROM documents WHERE id = %s", (doc_id,))
