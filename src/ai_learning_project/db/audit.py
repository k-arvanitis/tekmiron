"""Who uploaded or deleted which document, and when. Names are copied: the row outlives the document."""

import psycopg

from ai_learning_project.config import DATABASE_URL


def record(
    user_id: str,
    username: str,
    action: str,
    document_id: str,
    document_name: str,
    allowed_groups: list[str] | None = None,
):
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(
            "INSERT INTO audit_log (user_id, username, action, document_id, document_name, allowed_groups) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (user_id, username, action, document_id, document_name, allowed_groups),
        )
