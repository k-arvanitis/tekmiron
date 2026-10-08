import pytest

from ai_learning_project.citations import finalize_citations, format_source_reference


def make_source(source_id, **overrides):
    source = {
        "citation_id": None,
        "id": source_id,
        "source": "doc.pdf",
        "headings": ["Chapter 1"],
        "locations": [{"page_no": 3}],
    }
    source.update(overrides)
    return source


def test_finalize_citations_numbers_by_first_appearance_not_retrieval_order():
    sources = [make_source("bbb"), make_source("aaa")]
    answer = "First [[cite:kb:aaa]], then [[cite:kb:bbb]]."

    result = finalize_citations(answer, sources)

    assert result["answer"] == "First [1], then [2]."
    assert [s["id"] for s in result["sources"]] == ["aaa", "bbb"]


def test_finalize_citations_reuses_number_for_repeated_source():
    sources = [make_source("aaa")]
    answer = "[[cite:kb:aaa]] and again [[cite:kb:aaa]]."

    result = finalize_citations(answer, sources)

    assert result["answer"] == "[1] and again [1]."
    assert len(result["sources"]) == 1


def test_finalize_citations_raises_on_hallucinated_source_id():
    sources = [make_source("aaa")]
    answer = "Made up [[cite:kb:does-not-exist]]."

    with pytest.raises(ValueError):
        finalize_citations(answer, sources)


def test_finalize_citations_excludes_uncited_sources_from_public_list():
    sources = [make_source("aaa"), make_source("bbb")]
    answer = "Only cites [[cite:kb:aaa]]."

    result = finalize_citations(answer, sources)

    assert [s["id"] for s in result["sources"]] == ["aaa"]
    assert [s["id"] for s in result["retrieved_sources"]] == ["aaa", "bbb"]


def test_finalize_citations_resets_stale_citation_id_from_previous_turn():
    stale_source = make_source("aaa", citation_id=1)
    sources = [stale_source]
    answer = "No citations this turn."

    result = finalize_citations(answer, sources)

    assert stale_source["citation_id"] is None
    assert result["sources"] == []


def test_finalize_citations_no_citations_returns_answer_unchanged():
    sources = []
    answer = "I don't have information on that."

    result = finalize_citations(answer, sources)

    assert result["answer"] == answer
    assert result["sources"] == []


def test_format_source_reference_single_page():
    source = make_source("aaa", citation_id=1, locations=[{"page_no": 3}])

    assert format_source_reference(source) == "[1] doc.pdf — p. 3, Chapter 1"


def test_format_source_reference_multiple_pages_sorted_and_deduped():
    source = make_source(
        "aaa",
        citation_id=1,
        locations=[{"page_no": 4}, {"page_no": 3}, {"page_no": 4}],
    )

    assert format_source_reference(source) == "[1] doc.pdf — pp. 3, 4, Chapter 1"


def test_format_source_reference_missing_filename_and_locations():
    source = make_source("aaa", citation_id=1, source=None, locations=[], headings=[])

    assert format_source_reference(source) == "[1] Unknown source"
