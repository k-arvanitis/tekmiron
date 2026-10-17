import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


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


RETRIEVED = [
    {"doc_id": "d1", "content": "alpha beta gamma delta"},
    {"doc_id": "d1", "content": "mfa required for customer data"},
    {"doc_id": "d2", "content": "unrelated text here"},
]


def gold(quote, doc_id="d1", group=None):
    g = {"doc_id": doc_id, "quote": quote}
    if group:
        g["any_of_group"] = group
    return g


def test_ungrouped_one_rank_per_quote(ev):
    ranks = ev._gold_ranks([gold("alpha beta gamma delta"), gold("missing words")], RETRIEVED)
    assert ranks == [1, None]


def test_group_takes_best_member(ev):
    g = [gold("password twelve chars", group="x"), gold("mfa required for customer data", group="x")]
    assert ev._gold_ranks(g, RETRIEVED) == [2]


def test_group_with_no_member_found_is_none(ev):
    g = [gold("nothing here", group="x"), gold("nor here", group="x")]
    assert ev._gold_ranks(g, RETRIEVED) == [None]


def test_group_counts_once_next_to_ungrouped(ev):
    g = [gold("alpha beta gamma delta"), gold("zzz", group="x"), gold("mfa required for customer data", group="x")]
    assert ev._gold_ranks(g, RETRIEVED) == [1, 2]
