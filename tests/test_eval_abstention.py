import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_learning_project.prompts import REFUSAL_SENTENCE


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


@pytest.mark.parametrize(
    "text, expected",
    [
        ("", "empty"),
        ("  \n", "empty"),
        ("The budget is 5M.", "answered"),
        (REFUSAL_SENTENCE, "abstained"),
        (REFUSAL_SENTENCE.rstrip("."), "abstained"),
        (REFUSAL_SENTENCE + " The CEO is probably Jane.", "answered"),
    ],
)
def test_answer_status(ev, text, expected):
    assert ev._answer_status(text) == expected
