"""Check structured evidence against actual retrieved source text."""

import pytest

from tekmiron.citations import (
    finalize_answer,
    remove_markers,
    visible_answer,
)
from tekmiron.prompts import REFUSAL_SENTENCE
from tekmiron.schemas import AgentBlock, Evidence


def answer(source_ref="S1", quote="Claims are due within 30 days."):
    return AgentBlock(
        status="answered",
        answer=f"Submit claims within 30 days [[cite:{source_ref}]].",
        evidence=[Evidence(source_ref=source_ref, quote=quote)],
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

    assert result["answer"] == "Submit claims within 30 days [1]."
    assert result["sources"][0]["citation_id"] == 1
    assert result["sources"][0]["passages"][0]["chunk_id"] == "chunk-1"


def test_verified_quotes_reach_their_passage_and_failed_ones_do_not():
    sources = [
        {"id": "chunk-1", "source": "policy.pdf", "content": "Claims are due within 30 days."},
        {"id": "chunk-2", "source": "other.pdf", "content": "Refunds take ten working days."},
    ]
    block = AgentBlock(
        status="answered",
        answer="Within 30 days [[cite:S1]], refunds in 5 [[cite:S2]].",
        evidence=[
            Evidence(source_ref="S1", quote="Claims are due within 30 days."),
            Evidence(source_ref="S2", quote="Refunds take five working days."),
        ],
    )

    result = finalize_answer(block, sources, {"S1": "kb:chunk-1", "S2": "kb:chunk-2"})

    assert [p["quotes"] for s in result["sources"] for p in s["passages"]] == [
        ["Claims are due within 30 days."]
    ]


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
        answer="Submit claims within 30 days [[cite:S1]].",
        evidence=[
            Evidence(source_ref="S1", quote="Claims are due within 90 days."),
            Evidence(source_ref="S1", quote="Claims are due within 30 days."),
        ],
    )

    result = finalize_answer(response, sources, {"S1": "kb:chunk-1"})

    assert result["answer"] == "Submit claims within 30 days [1]."


def test_abstention_returns_refusal_without_citations(sources):
    result = finalize_answer(
        AgentBlock(status="abstained", answer="", evidence=[]), sources, {"S1": "kb:chunk-1"}
    )

    assert result["answer"] == REFUSAL_SENTENCE
    assert result["sources"] == []


def _two_sources():
    return [
        {"id": "a", "source": "a.pdf", "content": "Claims are due within 30 days."},
        {"id": "b", "source": "b.pdf", "content": "Refunds are paid within 10 days."},
    ]


REFS = {"S1": "kb:a", "S2": "kb:b"}


def test_marker_whose_quote_fails_is_removed_and_the_sentence_stays():
    response = AgentBlock(
        status="answered",
        answer="Claims take 30 days [[cite:S1]]. Refunds take 10 days [[cite:S2]].",
        evidence=[
            Evidence(source_ref="S1", quote="Claims are due within 30 days."),
            Evidence(source_ref="S2", quote="Refunds are paid within 99 days."),
        ],
    )

    result = finalize_answer(response, _two_sources(), REFS)

    assert result["answer"] == "Claims take 30 days [1]. Refunds take 10 days."
    assert [s["source"] for s in result["sources"]] == ["a.pdf"]


def test_marker_without_evidence_is_removed():
    response = AgentBlock(
        status="answered",
        answer="Claims take 30 days [[cite:S1]] [[cite:S2]].",
        evidence=[Evidence(source_ref="S1", quote="Claims are due within 30 days.")],
    )

    result = finalize_answer(response, _two_sources(), REFS)

    assert result["answer"] == "Claims take 30 days [1]."


def test_real_quotes_are_cited_at_the_end_when_the_model_wrote_no_marker():
    response = AgentBlock(
        status="answered",
        answer="Claims take 30 days.",
        evidence=[Evidence(source_ref="S1", quote="Claims are due within 30 days.")],
    )

    result = finalize_answer(response, _two_sources(), REFS)

    assert result["answer"] == "Claims take 30 days. [1]"


def test_markers_that_touch_are_one_citation_when_from_one_document():
    sources = [
        {"id": "a", "source": "a.pdf", "content": "Claims are due within 30 days."},
        {"id": "b", "source": "a.pdf", "content": "Refunds are paid within 10 days."},
    ]
    response = AgentBlock(
        status="answered",
        answer="Claims and refunds [[cite:S1]][[cite:S2]].",
        evidence=[
            Evidence(source_ref="S1", quote="Claims are due within 30 days."),
            Evidence(source_ref="S2", quote="Refunds are paid within 10 days."),
        ],
    )

    assert finalize_answer(response, sources, REFS)["answer"] == "Claims and refunds [1]."


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"status": "answered", "answer": "  ", "evidence": [Evidence(source_ref="S1", quote="q")]}, "require"),
        ({"status": "answered", "answer": "Text", "evidence": []}, "require"),
        ({"status": "abstained", "answer": "Text", "evidence": []}, "must have no"),
    ],
)
def test_status_must_match_the_fields(fields, message):
    with pytest.raises(ValueError, match=message):
        AgentBlock(**fields)


def test_remove_markers_for_the_judge():
    assert remove_markers("It is 30 days [[cite:S1]] [[cite:S2]].") == "It is 30 days."


@pytest.mark.parametrize(
    ("arguments", "visible"),
    [
        ("", ""),
        ('{"status": "answered", "ans', ""),
        ('{"status": "answered", "answer": "It is', "It is"),
        ('{"status": "answered", "answer": "It is 30 [', "It is 30"),
        ('{"status": "answered", "answer": "It is 30 [[cite:S', "It is 30"),
        ('{"status": "answered", "answer": "It is 30 [[cite:S1]', "It is 30"),
        ('{"status": "answered", "answer": "It is 30 [[cite:S1]].', "It is 30."),
        ('{"status": "answered", "answer": "Rate [a] is', "Rate [a] is"),
        ('{"status": "answered", "answer": "Line\\nnext', "Line\nnext"),
        ('{"status": "abstained", "answer": "", "evidence": []}', ""),
    ],
)
def test_visible_answer_reads_unfinished_json_and_hides_markers(arguments, visible):
    assert visible_answer(arguments) == visible
