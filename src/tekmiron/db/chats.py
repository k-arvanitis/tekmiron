"""Chat history shown to the user: one row per answered turn in Postgres."""

import json

from psycopg.types.json import Jsonb

from tekmiron.db.documents import _connect


def add_turn(
    user_id: str,
    thread_id: str,
    question: str,
    answer: str,
    sources: list[dict],
    metrics: dict | None = None,
    rounds: list[dict] | None = None,
):
    with _connect() as conn:
        conn.execute(
            "INSERT INTO chat_turns (user_id, thread_id, question, answer, sources, metrics, rounds) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            # default=str: chunk IDs can be UUID objects; None stays SQL NULL
            (
                user_id, thread_id, question, answer,
                Jsonb(sources, dumps=lambda o: json.dumps(o, default=str)),
                Jsonb(metrics, dumps=lambda o: json.dumps(o, default=str)) if metrics is not None else None,
                Jsonb(rounds, dumps=lambda o: json.dumps(o, default=str)) if rounds is not None else None,
            ),
        )


def list_conversations(user_id: str) -> list[dict]:
    """Newest chat first; a chat's title is its first question."""
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM ("
            "  SELECT DISTINCT ON (thread_id) thread_id, question AS title, created_at"
            "  FROM chat_turns WHERE user_id = %s ORDER BY thread_id, id"
            ") first_turns ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()


def get_turns(user_id: str, thread_id: str) -> list[dict]:
    with _connect() as conn:
        return conn.execute(
            "SELECT question, answer, sources, metrics, rounds, created_at FROM chat_turns "
            "WHERE user_id = %s AND thread_id = %s ORDER BY id",
            (user_id, thread_id),
        ).fetchall()


def delete_turns(user_id: str, thread_id: str) -> int:
    """Return how many turns were deleted; 0 means no such chat."""
    with _connect() as conn:
        return conn.execute(
            "DELETE FROM chat_turns WHERE user_id = %s AND thread_id = %s",
            (user_id, thread_id),
        ).rowcount
