"""Metrics of every attempted chat turn, answered or not.

No question or answer text, but rounds hold the agent's search queries and
unsupported the flagged answer sentences.
"""

import json

from psycopg.types.json import Jsonb

from tekmiron.db.documents import _connect

JSON_COLUMNS = {"tokens", "rounds", "unsupported"}
SORT_COLUMNS = {"latency_s", "cost_usd"}
# No rounds: they are long. Failures are the turns that did not end in an answer, abstention or decline.
SUMMARY = (
    "id, created_at, user_id, status, error_type, error_detail, latency_s, cost_usd, search_calls, unsupported, trace_id"
)
FAILED = "status IN ('error', 'validation_failed')"


def add(row: dict) -> int:
    """Insert one turn and return its id. Column names come from our code, values are parameters."""
    values = [
        # default=str: chunk IDs can be UUID objects
        # None stays SQL NULL: Jsonb(None) would store a JSON null
        Jsonb(value, dumps=lambda o: json.dumps(o, default=str))
        if column in JSON_COLUMNS and value is not None else value
        for column, value in row.items()
    ]
    marks = ", ".join(["%s"] * len(row))
    with _connect() as conn:
        return conn.execute(
            f"INSERT INTO turn_log ({', '.join(row)}) VALUES ({marks}) RETURNING id", values
        ).fetchone()["id"]


def set_unsupported(turn_log_id: int, sentences: list[str]):
    with _connect() as conn:
        conn.execute(
            "UPDATE turn_log SET unsupported = %s WHERE id = %s", (Jsonb(sentences), turn_log_id)
        )


def errors_per_day(days: int) -> list[dict]:
    with _connect() as conn:
        return conn.execute(
            f"SELECT created_at::date AS day, status, error_type, count(*)::int AS turns FROM turn_log "
            f"WHERE {FAILED} AND created_at > now() - make_interval(days => %s) "
            "GROUP BY 1, 2, 3 ORDER BY 1 DESC, 4 DESC",
            (days,),
        ).fetchall()


def latest_failures(limit: int) -> list[dict]:
    with _connect() as conn:
        return conn.execute(
            f"SELECT {SUMMARY} FROM turn_log WHERE {FAILED} ORDER BY id DESC LIMIT %s", (limit,)
        ).fetchall()


def slowest(by: str, limit: int) -> list[dict]:
    """Turns with the highest latency_s or cost_usd; `by` is checked because a column name cannot be a parameter."""
    if by not in SORT_COLUMNS:
        raise ValueError(f"Cannot sort by {by}")
    with _connect() as conn:
        return conn.execute(
            f"SELECT {SUMMARY} FROM turn_log ORDER BY {by} DESC NULLS LAST LIMIT %s", (limit,)
        ).fetchall()


def flagged(min_searches: int, limit: int) -> list[dict]:
    """Answered or abstained turns with unsupported sentences or many searches."""
    with _connect() as conn:
        return conn.execute(
            f"SELECT {SUMMARY} FROM turn_log WHERE status IN ('answered', 'abstained') "
            "AND (search_calls >= %s OR jsonb_array_length(unsupported) > 0) ORDER BY id DESC LIMIT %s",
            (min_searches, limit),
        ).fetchall()


# Medians and p95 cannot be combined from per-day values, so the totals are a second query.
AGGREGATES = (
    "count(*)::int AS turns, count(DISTINCT user_id)::int AS users, "
    "count(*) FILTER (WHERE status = 'answered')::int AS answered, "
    "count(*) FILTER (WHERE status = 'abstained')::int AS abstained, "
    f"count(*) FILTER (WHERE {FAILED})::int AS failed, "
    "count(*) FILTER (WHERE jsonb_array_length(unsupported) > 0)::int AS unsupported, "
    "percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_s) AS latency_p50, "
    "percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_s) AS latency_p95, "
    "percentile_cont(0.5) WITHIN GROUP (ORDER BY cost_usd) AS cost_p50, "
    "coalesce(sum(cost_usd), 0) AS cost_total"
)


def overview(days: int) -> dict:
    """Per-day and whole-window aggregates over the last `days` days."""
    since = "created_at > now() - make_interval(days => %s)"
    with _connect() as conn:
        per_day = conn.execute(
            f"SELECT created_at::date AS day, {AGGREGATES} FROM turn_log WHERE {since} GROUP BY 1 ORDER BY 1",
            (days,),
        ).fetchall()
        total = conn.execute(f"SELECT {AGGREGATES} FROM turn_log WHERE {since}", (days,)).fetchone()
    return {"days": per_day, "total": total}
