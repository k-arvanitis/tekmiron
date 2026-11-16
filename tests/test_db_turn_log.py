"""The turn_log insert uses parameters, never string-built values."""

from unittest.mock import MagicMock

import pytest
from psycopg.types.json import Jsonb

from tekmiron.db import turn_log


def _conn(monkeypatch):
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.execute.return_value.fetchone.return_value = {"id": 7}
    monkeypatch.setattr(turn_log, "_connect", lambda: conn)
    return conn


def test_add_returns_the_id_and_passes_values_as_parameters(monkeypatch):
    conn = _conn(monkeypatch)

    new_id = turn_log.add({"user_id": "alice' --", "status": "answered", "rounds": [{"tool": "x"}]})

    sql, params = conn.execute.call_args.args
    assert new_id == 7
    assert "alice" not in sql
    assert sql.count("%s") == 3
    assert params[0] == "alice' --"
    assert isinstance(params[2], Jsonb)


def test_set_unsupported_updates_one_row(monkeypatch):
    conn = _conn(monkeypatch)

    turn_log.set_unsupported(7, ["a sentence"])

    sql, params = conn.execute.call_args.args
    assert sql.count("%s") == 2
    assert params[1] == 7


def test_slowest_only_sorts_by_known_columns(monkeypatch):
    conn = _conn(monkeypatch)

    with pytest.raises(ValueError):
        turn_log.slowest("user_id; DROP TABLE turn_log", 5)
    conn.execute.assert_not_called()


def test_a_missing_json_value_stays_sql_null(monkeypatch):
    conn = _conn(monkeypatch)

    turn_log.add({"status": "error", "rounds": None})

    assert conn.execute.call_args.args[1] == ["error", None]
