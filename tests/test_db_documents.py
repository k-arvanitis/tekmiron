"""Check the registry SQL is parameterized, with the connection mocked."""

from unittest.mock import MagicMock

import pytest

from ai_learning_project.db import documents


@pytest.fixture
def conn(monkeypatch):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    monkeypatch.setattr(documents, "_connect", lambda: connection)
    return connection


def test_insert_passes_values_as_parameters_not_in_the_sql(conn):
    documents.insert("id1", "report", "report.pdf", "document", "/p", ["/HR"])

    sql, params = conn.execute.call_args.args
    assert params == ("id1", "report", "report.pdf", "document", "/p", ["/HR"])
    assert "report" not in sql
    assert sql.count("%s") == 6


def test_set_status_stores_the_error(conn):
    documents.set_status("id1", "failed", "boom")

    assert conn.execute.call_args.args[1] == ("failed", "boom", "id1")
