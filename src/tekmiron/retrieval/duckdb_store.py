"""Load processed Excel sheets into an in-memory DuckDB, one connection per call."""

import re

import duckdb

from tekmiron.config import (
    DUCKDB_MEMORY_LIMIT,
    DUCKDB_THREADS,
    PROCESSED_DIR,
)


def table_name(document_name: str, sheet_name: str) -> str:
    return re.sub(r"\W", "_", f"{document_name}_{sheet_name}")


def load_tables(sheets: dict[str, tuple[str, str]]) -> duckdb.DuckDBPyConnection:
    """Load the given {table_name: (document_name, sheet_name)} sheets."""
    con = duckdb.connect()

    for table, (document_name, sheet_name) in sheets.items():
        csv_path = PROCESSED_DIR / document_name / sheet_name / "cleaned.csv"
        con.execute(
            f'CREATE OR REPLACE TABLE "{table}" AS SELECT * FROM read_csv(?)',
            [str(csv_path)],
        )

    con.execute(f"SET memory_limit='{DUCKDB_MEMORY_LIMIT}'")
    con.execute(f"SET threads={DUCKDB_THREADS}")
    # Model-written SQL must not be able to read other files
    con.execute("SET enable_external_access=false")
    return con


NOT_A_LOOKUP = re.compile(
    r"\b(count|sum|avg|min|max|median|stddev)\s*\(|\b(group\s+by|distinct|join|union|over)\b", re.IGNORECASE
)


def _plain(cell):
    return cell if isinstance(cell, (int, float, str, bool, type(None))) else str(cell)


def query_result(con: duckdb.DuckDBPyConnection, sql: str, limit: int = 20) -> dict | None:
    """What a query returned, with column names, for the citation; None if it fails or is long."""
    try:
        cursor = con.execute(sql)
        rows = cursor.fetchmany(limit + 1)
    except duckdb.Error:
        return None
    if not rows or len(rows) > limit:
        return None
    return {"columns": [c[0] for c in cursor.description], "rows": [[_plain(c) for c in r] for r in rows]}


def used_rows(con: duckdb.DuckDBPyConnection, sql: str, table: str, limit: int = 20) -> dict | None:
    """The rows a simple lookup of one table read, with their column names, for the citation.

    ponytail: only `SELECT ... FROM table [WHERE/ORDER/LIMIT]`; sums, counts, joins and
    subqueries have no single source row and give None, as does a result over `limit` rows.
    """
    match = re.match(rf'\s*select\s.+?\sfrom\s+"?{re.escape(table)}"?(?P<rest>\s.*)?$', sql, re.IGNORECASE | re.DOTALL)
    if not match or NOT_A_LOOKUP.search(sql) or len(re.findall(r"\bselect\b", sql, re.IGNORECASE)) > 1:
        return None
    numbered = f'(SELECT row_number() OVER () - 1 AS _row, * FROM "{table}") AS "{table}"'
    try:
        cursor = con.execute(f"SELECT * FROM {numbered}{match['rest'] or ''}")
        rows = cursor.fetchmany(limit + 1)
    except duckdb.Error:
        return None
    if not rows or len(rows) > limit:
        return None
    return {
        "columns": [c[0] for c in cursor.description[1:]],
        "rows": [
            {"row": r[0], "cells": [_plain(c) for c in r[1:]]}
            for r in rows
        ],
    }


def describe_table(con: duckdb.DuckDBPyConnection, table: str, sample_rows: int = 3):
    columns = con.execute(f'DESCRIBE "{table}"').fetchall()
    sample = con.execute(f'SELECT * FROM "{table}" LIMIT {sample_rows}').fetchall()
    cols = ", ".join(f"{name} ({dtype})" for name, dtype, *_ in columns)
    return f"Table {table}\nColumns: {cols}\nSample rows: {sample}"
