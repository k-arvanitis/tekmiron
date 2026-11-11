"""Load processed Excel sheets into an in-memory DuckDB, one connection per call."""

import re

import duckdb

from ai_learning_project.config import (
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


def describe_table(con: duckdb.DuckDBPyConnection, table: str, sample_rows: int = 3):
    columns = con.execute(f'DESCRIBE "{table}"').fetchall()
    sample = con.execute(f'SELECT * FROM "{table}" LIMIT {sample_rows}').fetchall()
    cols = ", ".join(f"{name} ({dtype})" for name, dtype, *_ in columns)
    return f"Table {table}\nColumns: {cols}\nSample rows: {sample}"
