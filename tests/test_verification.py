"""Check the answer check without calling a model."""

from unittest.mock import Mock

from tekmiron import verification
from tekmiron.config import VERIFIER_TIMEOUT_MS
from tekmiron.verification import (
    AnswerCheck,
    SentenceCheck,
    find_unsupported,
)

FINAL = {
    "answer": "It is 30 days [1]. It is free [1].",
    "sources": [
        {"source": "a.pdf", "passages": [{"content": "Claims are due in 30 days."}]}
    ],
}


def _fake_model(monkeypatch, *checks):
    model = Mock()
    model.with_structured_output.return_value.invoke.return_value = AnswerCheck(
        sentences=[
            SentenceCheck(sentence=sentence, evidence="", verdict=verdict)
            for sentence, verdict in checks
        ]
    )
    constructor = Mock(return_value=model)
    monkeypatch.setattr(verification, "ChatOpenRouter", constructor)
    return constructor, model


def test_every_verdict_other_than_supported_counts(monkeypatch):
    _fake_model(
        monkeypatch,
        ("It is 30 days [1].", "supported"),
        ("It is free [1].", "not_found"),
        ("It is 90 days [1].", "contradicted"),
    )

    assert find_unsupported(FINAL) == ["It is free [1].", "It is 90 days [1]."]


def test_a_bare_citation_marker_is_not_a_claim(monkeypatch):
    _fake_model(
        monkeypatch,
        ("[1]", "not_found"),
        ("[1] [2]", "not_found"),
        ("It is free [1].", "not_found"),
    )

    assert find_unsupported(FINAL) == ["It is free [1]."]


def test_the_model_sees_the_file_name_the_passage_and_the_answer(monkeypatch):
    _, model = _fake_model(monkeypatch)

    find_unsupported(FINAL)

    prompt = model.with_structured_output.return_value.invoke.call_args.args[0]
    assert "File: a.pdf\nClaims are due in 30 days." in prompt
    assert FINAL["answer"] in prompt


def test_timeout_comes_from_config_retries_and_thinking_are_off(monkeypatch):
    constructor, _ = _fake_model(monkeypatch)

    find_unsupported(FINAL)

    assert constructor.call_args.kwargs["timeout"] == VERIFIER_TIMEOUT_MS
    assert constructor.call_args.kwargs["max_retries"] == 0
    assert constructor.call_args.kwargs["reasoning"] == {"effort": "low"}


def test_a_refusal_is_not_checked(monkeypatch):
    constructor, _ = _fake_model(monkeypatch)

    assert find_unsupported({"answer": "Not found.", "sources": []}) == []
    constructor.assert_not_called()
