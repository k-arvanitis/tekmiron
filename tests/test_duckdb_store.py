import importlib
import sys
from types import SimpleNamespace

import duckdb
import pytest

from ai_learning_project.retrieval import duckdb_store
from ai_learning_project.retrieval.duckdb_store import describe_table, table_name


def _con():
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE t AS SELECT * FROM (VALUES ('IT', 60), ('HR', 12)) "
        "AS v(department, headcount)"
    )
    return con


@pytest.fixture
def excel(monkeypatch):
    """tools.excel with the retriever stubbed and its module-level `con` replaced."""
    monkeypatch.setitem(
        sys.modules,
        "ai_learning_project.retrieval.retriever",
        SimpleNamespace(search_summaries=None),
    )
    monkeypatch.setattr(duckdb_store, "load_tables", _con)
    sys.modules.pop("ai_learning_project.tools.excel", None)
    yield importlib.import_module("ai_learning_project.tools.excel")
    sys.modules.pop("ai_learning_project.tools.excel", None)


def test_table_name_replaces_unsafe_characters():
    assert table_name("Salary_Bands_2026", "Salary Bands") == (
        "Salary_Bands_2026_Salary_Bands"
    )


def test_run_sql_returns_rows_as_text(excel):
    assert excel.run_sql.func("SELECT headcount FROM t WHERE department = 'IT'") == "[(60,)]"


def test_run_sql_rejects_non_select_and_stacked_statements(excel):
    assert "Only a single" in excel.run_sql.func("DROP TABLE t")
    assert "Only a single" in excel.run_sql.func("SELECT 1; DROP TABLE t")
    assert excel.con.execute("SELECT count(*) FROM t").fetchone()[0] == 2


def test_run_sql_reports_errors_and_empty_results_as_text(excel):
    assert excel.run_sql.func("SELECT nope FROM t").startswith("SQL error")
    assert excel.run_sql.func("SELECT * FROM t WHERE department = 'X'") == "0 rows"


def test_run_sql_limits_rows(excel, monkeypatch):
    monkeypatch.setattr(excel, "MAX_SQL_ROWS", 1)
    assert excel.run_sql.func("SELECT * FROM t") == "[('IT', 60)]"


def test_describe_table_lists_columns_and_samples():
    text = describe_table(_con(), "t", sample_rows=1)
    assert "department (VARCHAR)" in text
    assert "('IT', 60)" in text
