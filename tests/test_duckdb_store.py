import duckdb

from ai_learning_project.retrieval.duckdb_store import (
    describe_table,
    run_query,
    table_name,
)


def _con():
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE t AS SELECT * FROM (VALUES ('IT', 60), ('HR', 12)) "
        "AS v(department, headcount)"
    )
    return con


def test_table_name_replaces_unsafe_characters():
    assert table_name("Salary_Bands_2026", "Salary Bands") == (
        "Salary_Bands_2026_Salary_Bands"
    )


def test_run_query_returns_rows_as_text():
    result = run_query(_con(), "SELECT headcount FROM t WHERE department = 'IT'")
    assert result == "headcount\n60"


def test_run_query_rejects_non_select_and_stacked_statements():
    con = _con()
    assert "Only a single SELECT" in run_query(con, "DROP TABLE t")
    assert "Only a single SELECT" in run_query(con, "SELECT 1; DROP TABLE t")
    assert con.execute("SELECT count(*) FROM t").fetchone()[0] == 2


def test_run_query_reports_errors_and_empty_results_as_text():
    con = _con()
    assert run_query(con, "SELECT nope FROM t").startswith("SQL error")
    assert run_query(con, "SELECT * FROM t WHERE department = 'X'").startswith("0 rows")


def test_run_query_truncates_to_max_rows():
    result = run_query(_con(), "SELECT * FROM t", max_rows=1)
    assert result.endswith("... truncated to the first 1 rows")


def test_describe_table_lists_quoted_columns_and_samples():
    text = describe_table(_con(), "t", sample_rows=1)
    assert '"department" (VARCHAR)' in text
    assert "('IT', 60)" in text
