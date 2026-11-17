import importlib
import sys
from types import SimpleNamespace

import duckdb
import pytest

from tekmiron.retrieval import duckdb_store
from tekmiron.retrieval.duckdb_store import (
    describe_table,
    load_tables,
    table_name,
)


def _con():
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE t AS SELECT * FROM (VALUES ('IT', 60), ('HR', 12)) "
        "AS v(department, headcount)"
    )
    return con


@pytest.fixture
def run_sql(monkeypatch):
    """A run_sql tool bound to a small table, with the retriever stubbed."""
    monkeypatch.setitem(
        sys.modules,
        "tekmiron.retrieval.retriever",
        SimpleNamespace(search_summaries=None),
    )
    sys.modules.pop("tekmiron.tools.excel", None)
    excel = importlib.import_module("tekmiron.tools.excel")
    con = _con()
    yield excel, con, excel.make_run_sql(con).func
    sys.modules.pop("tekmiron.tools.excel", None)


def test_table_name_replaces_unsafe_characters():
    assert table_name("Salary_Bands_2026", "Salary Bands") == (
        "Salary_Bands_2026_Salary_Bands"
    )


def test_run_sql_returns_rows_as_text(run_sql):
    _, _, run = run_sql
    assert run("SELECT headcount FROM t WHERE department = 'IT'") == "[(60,)]"


def test_run_sql_rejects_non_select_and_stacked_statements(run_sql):
    _, con, run = run_sql
    assert "Only a single" in run("DROP TABLE t")
    assert "Only a single" in run("SELECT 1; DROP TABLE t")
    assert con.execute("SELECT count(*) FROM t").fetchone()[0] == 2


def test_run_sql_reports_errors_and_empty_results_as_text(run_sql):
    _, _, run = run_sql
    assert run("SELECT nope FROM t").startswith("SQL error")
    assert run("SELECT * FROM t WHERE department = 'X'") == "0 rows"


def test_run_sql_stops_a_query_that_runs_too_long(run_sql, monkeypatch):
    excel, _, run = run_sql
    monkeypatch.setattr(excel, "SQL_TIMEOUT_S", 0.2)
    slow = "SELECT count(*) FROM range(100000000) a, range(100000000) b"
    assert run(slow).startswith("SQL error")


def test_run_sql_limits_rows(run_sql, monkeypatch):
    excel, _, run = run_sql
    monkeypatch.setattr(excel, "MAX_SQL_ROWS", 1)
    assert run("SELECT * FROM t") == "[('IT', 60)]"


def test_describe_table_lists_columns_and_samples():
    text = describe_table(_con(), "t", sample_rows=1)
    assert "department (VARCHAR)" in text
    assert "('IT', 60)" in text


def test_load_tables_reads_only_the_given_sheets_from_disk(tmp_path, monkeypatch):
    # Sheets written after import (an upload) must load without a restart
    monkeypatch.setattr(duckdb_store, "PROCESSED_DIR", tmp_path)
    for doc in ("New_Upload", "Other"):
        (tmp_path / doc / "Sheet 1").mkdir(parents=True)
        (tmp_path / doc / "Sheet 1" / "cleaned.csv").write_text("team,size\nIT,60\n")

    con = load_tables({"New_Upload_Sheet_1": ("New_Upload", "Sheet 1")})

    assert con.execute("SELECT size FROM New_Upload_Sheet_1").fetchall() == [(60,)]
    assert [t for (t,) in con.execute("SHOW TABLES").fetchall()] == ["New_Upload_Sheet_1"]
    with pytest.raises(duckdb.Error):
        con.execute(f"SELECT * FROM read_csv('{tmp_path}/Other/Sheet 1/cleaned.csv')")


def test_loaded_connection_has_a_memory_and_thread_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(duckdb_store, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(duckdb_store, "DUCKDB_MEMORY_LIMIT", "256MB")
    monkeypatch.setattr(duckdb_store, "DUCKDB_THREADS", 1)

    con = load_tables({})

    assert con.execute("SELECT current_setting('threads')").fetchone()[0] == 1
    assert "MiB" in con.execute("SELECT current_setting('memory_limit')").fetchone()[0]


def _numbered_con():
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE t AS SELECT * FROM (VALUES ('IT', 'Senior', 49600), ('IT', 'Junior', 30000), "
        "('HR', 'Senior', 45000)) AS v(department, level, min_gbp)"
    )
    return con


def test_used_rows_finds_the_rows_a_lookup_read():
    found = duckdb_store.used_rows(
        _numbered_con(), "SELECT min_gbp FROM t WHERE department = 'IT' AND level = 'Senior'", "t"
    )

    assert found["columns"] == ["department", "level", "min_gbp"]
    assert found["rows"] == [{"row": 0, "cells": ["IT", "Senior", 49600]}]


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT SUM(min_gbp) FROM t",
        "SELECT COUNT(*) FROM t WHERE department = 'IT'",
        "SELECT department FROM t GROUP BY department",
        "SELECT * FROM t WHERE min_gbp > (SELECT AVG(min_gbp) FROM t)",
        "SELECT * FROM t WHERE nonexistent = 1",
        "SELECT * FROM t WHERE department = 'nobody'",
    ],
)
def test_used_rows_is_none_without_a_single_source_row(sql):
    assert duckdb_store.used_rows(_numbered_con(), sql, "t") is None


def test_used_rows_is_none_over_the_limit():
    assert duckdb_store.used_rows(_numbered_con(), "SELECT * FROM t", "t", limit=2) is None


def test_query_result_has_column_names_for_a_sum():
    result = duckdb_store.query_result(_numbered_con(), "SELECT SUM(min_gbp) AS total FROM t")

    assert result == {"columns": ["total"], "rows": [[124600]]}


def test_query_result_is_none_for_a_failing_or_empty_query():
    assert duckdb_store.query_result(_numbered_con(), "SELECT nope FROM t") is None
    assert duckdb_store.query_result(_numbered_con(), "SELECT * FROM t WHERE min_gbp < 0") is None
