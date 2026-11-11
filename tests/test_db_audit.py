"""The audit insert uses parameters, never string-built SQL."""

from unittest.mock import MagicMock

from ai_learning_project.db import audit


def test_record_passes_values_as_parameters(monkeypatch):
    conn = MagicMock()
    conn.__enter__.return_value = conn
    monkeypatch.setattr(audit.psycopg, "connect", lambda url: conn)

    audit.record("u1", "karvanitis", "delete", "doc_1", "report", ["/HR"])

    sql, params = conn.execute.call_args.args
    assert params == ("u1", "karvanitis", "delete", "doc_1", "report", ["/HR"])
    assert "karvanitis" not in sql
    assert sql.count("%s") == 6
