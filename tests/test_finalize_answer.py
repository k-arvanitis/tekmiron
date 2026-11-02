"""Check structured evidence against actual retrieved source text."""

import pytest

from ai_learning_project.citations import finalize_answer
from ai_learning_project.prompts import REFUSAL_SENTENCE
from ai_learning_project.schemas import AgentBlock, AnswerBlock, Evidence


def answer(source_ref="S1", quote="Claims are due within 30 days."):
    return AgentBlock(
        status="answered",
        blocks=[
            AnswerBlock(
                text="Submit claims within 30 days.",
                evidence=[Evidence(source_ref=source_ref, quote=quote)],
            )
        ],
    )


@pytest.fixture
def sources():
    return [
        {
            "id": "chunk-1",
            "source": "policy.pdf",
            "content": "Claims are due within 30 days.",
            "locations": [{"page_no": 3}],
        }
    ]


def test_valid_quote_produces_public_citation_and_passage(sources):
    result = finalize_answer(answer(), sources, {"S1": "kb:chunk-1"})

    assert result["answer"] == "Submit claims within 30 days. [1]"
    assert result["sources"][0]["citation_id"] == 1
    assert result["sources"][0]["passages"][0]["chunk_id"] == "chunk-1"


def test_unknown_source_is_rejected(sources):
    with pytest.raises(ValueError, match="Unknown source: S99"):
        finalize_answer(answer(source_ref="S99"), sources, {"S1": "kb:chunk-1"})


@pytest.mark.parametrize("quote", ["Claims are due within 90 days.", "   "])
def test_invalid_quote_is_rejected(sources, quote):
    with pytest.raises(ValueError, match="Quote does not match source: S1"):
        finalize_answer(answer(quote=quote), sources, {"S1": "kb:chunk-1"})


def test_abstention_returns_refusal_without_citations(sources):
    result = finalize_answer(
        AgentBlock(status="abstained", blocks=[]), sources, {"S1": "kb:chunk-1"}
    )

    assert result["answer"] == REFUSAL_SENTENCE
    assert result["sources"] == []
