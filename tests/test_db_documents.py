"""Check the registry SQL is parameterized, with the connection mocked."""

from unittest.mock import MagicMock

import pytest

from tekmiron.db import documents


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


def test_finish_saves_the_time_then_the_status(conn):
    documents.finish("id1", "failed", "boom", 1.5)

    assert [c.args[1] for c in conn.execute.call_args_list] == [(1.5, "id1"), ("failed", "boom", "id1")]


def test_set_processing_time_updates_the_row(conn):
    documents.set_processing_time("id1", 12.3)

    assert conn.execute.call_args.args[1] == (12.3, "id1")


def test_locate_remaps_a_path_from_another_machine(tmp_path):
    host = "/home/someone/tekmiron/data/uploads/doc_104/Customers.csv"

    assert documents.locate(host, tmp_path) == tmp_path / "doc_104" / "Customers.csv"
