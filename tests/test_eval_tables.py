import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

ALL_TABLES = ["Sales_2026_Summary", "Sales_2026_Sales", "Revenue_Forecast_2027_Forecast"]


@pytest.fixture
def ev(monkeypatch):
    """eval/evaluation.py with the retriever stubbed (it loads models on import)."""
    monkeypatch.setitem(
        sys.modules,
        "ai_learning_project.retrieval.retriever",
        SimpleNamespace(retrieve=None),
    )
    path = Path(__file__).parents[1] / "eval" / "evaluation.py"
    spec = importlib.util.spec_from_file_location("eval_evaluation", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fake_tool(monkeypatch, func):
    con = MagicMock()
    con.execute.return_value.fetchall.return_value = [(t,) for t in ALL_TABLES]
    monkeypatch.setitem(
        sys.modules,
        "ai_learning_project.tools.excel",
        SimpleNamespace(answer_from_tables=SimpleNamespace(func=func), con=con),
    )


def tool_returning(answer, tables, sql=(), results=()):
    artifact = {
        "tables": [f"Table {t}\nColumns: x" for t in tables],
        "sql_queries": list(sql),
        "tool_results": list(results),
    }
    return lambda question: (answer, artifact)


def question(gold_tables, gold_answer):
    return {
        "qa_id": "q1",
        "question": "?",
        "gold_tables": gold_tables,
        "gold_answer": gold_answer,
    }


def test_pair_rank_beats_later_single_match(ev):
    quote = "alpha beta gamma delta epsilon zeta eta theta iota kappa"
    texts = (
        ["x"] * 2
        + ["alpha beta gamma delta epsilon", "zeta eta theta iota kappa"]
        + ["y"] * 3
        + [quote]
    )
    assert ev._first_gold_rank(texts, quote) == 4


def test_first_gold_rank_not_found(ev):
    assert ev._first_gold_rank(["x", "y"], "alpha beta gamma") is None


@pytest.mark.parametrize(
    "gold, answer, expected",
    [
        ("£1,051,231", "Total was 1051231.00", True),
        ("£1,051,231", "Total was £1,051,000", False),
        ("£49,600-£62,000", "Range is 49600 to 62000", True),
        ("£49,600-£62,000", "Starts at 49600", False),
        ("Enterprise", "The segment is enterprise.", True),
        ("Enterprise", "The segment is SMB.", False),
    ],
)
def test_answer_correct(ev, gold, answer, expected):
    assert ev._answer_correct(answer, gold) is expected


def test_table_rank_metrics(ev, monkeypatch):
    fake_tool(
        monkeypatch,
        tool_returning(
            "£1,112,400",
            ["Sales_2026_Summary", "Revenue_Forecast_2027_Forecast"],
            sql=["SELECT * FROM Revenue_Forecast_2027_Forecast"],
            results=["[(1112400,)]"],
        ),
    )
    out = ev.evaluate_table_questions(
        [question(["Revenue_Forecast_2027_Forecast"], "£1,112,400")], ""
    )
    assert out["per_question"][0]["gold_ranks"] == [2]
    assert out["metrics"] == {
        "recall_at_1": 0.0,
        "recall_at_3": 1.0,
        "complete_at_5": 1.0,
        "used_hit": 1.0,
        "sql_error": 0.0,
        "correct": 1.0,
    }


def test_two_gold_tables_partial_recall(ev, monkeypatch):
    fake_tool(monkeypatch, tool_returning("x", ["Sales_2026_Summary"]))
    out = ev.evaluate_table_questions(
        [question(["Sales_2026_Summary", "Revenue_Forecast_2027_Forecast"], "x")], ""
    )
    assert out["per_question"][0]["gold_ranks"] == [1, None]
    assert out["metrics"]["recall_at_1"] == 0.5
    assert out["metrics"]["complete_at_5"] == 0.0


def test_sql_error_uses_last_result(ev, monkeypatch):
    fake_tool(
        monkeypatch,
        tool_returning("1", ["Sales_2026_Sales"], results=["SQL error: bad", "[(1,)]"]),
    )
    out = ev.evaluate_table_questions([question(["Sales_2026_Sales"], "1")], "")
    assert out["metrics"]["sql_error"] == 0.0

    fake_tool(
        monkeypatch,
        tool_returning("1", ["Sales_2026_Sales"], results=["[(1,)]", "SQL error: bad"]),
    )
    out = ev.evaluate_table_questions([question(["Sales_2026_Sales"], "1")], "")
    assert out["metrics"]["sql_error"] == 1.0


def test_tool_crash_counts_as_miss(ev, monkeypatch):
    def boom(q):
        raise RuntimeError("down")

    fake_tool(monkeypatch, boom)
    out = ev.evaluate_table_questions([question(["Sales_2026_Sales"], "1")], "")
    assert out["per_question"][0]["gold_ranks"] == [None]
    assert out["metrics"]["recall_at_3"] == 0.0
    assert out["metrics"]["correct"] == 0.0
    assert out["metrics"]["sql_error"] == 1.0


def test_numbers_ignores_float_noise(ev):
    assert ev._numbers("[(93531.87000000001,)]") == {93531.87}
    assert ev._numbers("[(2939941.729999998,)]") == {2939941.73}
