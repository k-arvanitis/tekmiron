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


@pytest.mark.parametrize(
    ("content", "quote"),
    [
        ("Invoice No:\nINV-2026-0417\nInvoice Date:", "Invoice No: INV-2026-0417"),
        ("SQL: SELECT 1\nResult: [(528686.08,)]", "(528686.08)"),
        ("Claims   are due\nwithin 30 days.", "claims are due within 30 days"),
        # stitched: two real passages that are not adjacent in the source
        (
            "Reporting enhancements\n1\nGrow Nova adoption\nExpanded management exports and dashboard options.",
            "Reporting enhancements\nExpanded management exports and dashboard options.",
        ),
        (
            "Opening paragraph about travel. Claims are due within 30 days. Many other words here.",
            "Opening paragraph about travel... Claims are due within 30 days.",
        ),
    ],
)
def test_quote_is_matched_on_words_and_stitched_pieces(content, quote):
    sources = [{"id": "chunk-1", "source": "a.pdf", "content": content, "locations": []}]
    result = finalize_answer(answer(quote=quote), sources, {"S1": "kb:chunk-1"})

    assert result["sources"][0]["citation_id"] == 1


@pytest.mark.parametrize(
    "quote",
    [
        "Claims are due within 90 days.",
        "Claims are due within 30 days.\nRefunds are paid within 10 days.",  # one piece invented
        "Claims are due\n99 days",  # a short piece is checked too
        "within 30\n30 days",  # no piece long enough to anchor the quote
        "due with",  # part of a word is not a match
    ],
)
def test_changed_or_invented_quotes_still_fail(sources, quote):
    with pytest.raises(ValueError, match="Quote does not match source: S1"):
        finalize_answer(answer(quote=quote), sources, {"S1": "kb:chunk-1"})


def test_bad_evidence_item_is_dropped_when_another_one_is_valid(sources):
    response = AgentBlock(
        status="answered",
        blocks=[
            AnswerBlock(
                text="Submit claims within 30 days.",
                evidence=[
                    Evidence(source_ref="S1", quote="Claims are due within 90 days."),
                    Evidence(source_ref="S1", quote="Claims are due within 30 days."),
                ],
            )
        ],
    )

    result = finalize_answer(response, sources, {"S1": "kb:chunk-1"})

    assert result["answer"] == "Submit claims within 30 days. [1]"


def test_abstention_returns_refusal_without_citations(sources):
    result = finalize_answer(
        AgentBlock(status="abstained", blocks=[]), sources, {"S1": "kb:chunk-1"}
    )

    assert result["answer"] == REFUSAL_SENTENCE
    assert result["sources"] == []
