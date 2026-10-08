"""Load every processed Excel sheet into an in-memory DuckDB."""

import re
from pathlib import Path

import duckdb

from ai_learning_project.config import PROCESSED_DIR


def table_name(document_name: str, sheet_name: str) -> str:
    return re.sub(r"\W", "_", f"{document_name}_{sheet_name}")


def load_tables(
    processed_dir: str | Path = PROCESSED_DIR,
) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()

    for csv_path in Path(processed_dir).glob("*/*/cleaned.csv"):
        sheet_dir = csv_path.parent
        table = table_name(sheet_dir.parent.name, sheet_dir.name)
        con.execute(
            f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM read_csv(?)",
            [str(csv_path)],
        )

    if not con.execute("SHOW TABLES").fetchall():
        raise FileNotFoundError(f"No cleaned.csv sheets found under {processed_dir}")

    # Model-written SQL must not be able to read other files
    con.execute("SET enable_external_access=false")
    return con


def describe_table(con: duckdb.DuckDBPyConnection, table: str, sample_rows: int = 3):
    columns = con.execute(f'DESCRIBE "{table}"').fetchall()
    sample = con.execute(f'SELECT * FROM "{table}" LIMIT {sample_rows}').fetchall()
    cols = ", ".join(f"{name} ({dtype})" for name, dtype, *_ in columns)
    return f"Table {table}\nColumns: {cols}\nSample rows: {sample}"
