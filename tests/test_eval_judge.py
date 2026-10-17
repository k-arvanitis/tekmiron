import importlib.util
import json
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
        SimpleNamespace(retrieve=lambda query, limit=10: []),
    )
    path = Path(__file__).parents[1] / "eval" / "evaluation.py"
    spec = importlib.util.spec_from_file_location("eval_evaluation", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_evaluate_judge(ev, monkeypatch, tmp_path):
    rows = [
        {"qa_id": "a", "answerable": True, "correct": False, "final_answer": "14 April 2026"},
        {"qa_id": "b", "answerable": True, "correct": True, "final_answer": "wrong"},
        {"qa_id": "c", "answerable": False, "correct": True, "final_answer": "refused"},
    ]
    run = tmp_path / "run.json"
    run.write_text(json.dumps({"per_question": rows}))
    questions = [
        {"qa_id": q, "question": "q", "gold_answer": "g"} for q in ("a", "b", "c")
    ]
    monkeypatch.setattr(
        ev, "_judge", lambda q, g, a: ev.Verdict(reasoning="r", correct=a != "wrong")
    )

    out = ev.evaluate_judge(questions, run, [], "n")

    assert [r["qa_id"] for r in out["per_question"]] == ["a", "b"]  # unanswerable skipped
    assert out["metrics"]["disagreements"] == ["a", "b"]
    assert out["metrics"]["agreement"] == 0

    only_a = ev.evaluate_judge(questions, run, ["a"], "n")
    assert [r["qa_id"] for r in only_a["per_question"]] == ["a"]
