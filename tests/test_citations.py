import pytest

from tekmiron.citations import finalize_citations, format_source_reference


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
    sources = [make_source("bbb", source="b.pdf"), make_source("aaa", source="a.pdf")]
    answer = "First [[cite:S9]], then [[cite:S2]]."

    result = finalize_citations(answer, sources, {"S9": "kb:aaa", "S2": "kb:bbb"})

    assert result["answer"] == "First [1], then [2]."
    assert [d["source"] for d in result["sources"]] == ["a.pdf", "b.pdf"]


def test_finalize_citations_same_file_shares_number():
    sources = [make_source("aaa"), make_source("bbb")]
    answer = "A [[cite:S1]]. B [[cite:S2]]."

    result = finalize_citations(answer, sources, {"S1": "kb:aaa", "S2": "kb:bbb"})

    assert result["answer"] == "A [1]. B [1]."
    assert len(result["sources"]) == 1
    assert [p["chunk_id"] for p in result["sources"][0]["passages"]] == ["aaa", "bbb"]


def test_finalize_citations_reuses_number_for_repeated_source():
    sources = [make_source("aaa")]
    answer = "[[cite:S1]] and again [[cite:S1]]."

    result = finalize_citations(answer, sources, {"S1": "kb:aaa", "S2": "kb:bbb"})

    assert result["answer"] == "[1] and again [1]."
    assert len(result["sources"]) == 1


def test_finalize_citations_merges_repeated_marker_across_newline():
    sources = [make_source("aaa"), make_source("bbb")]
    answer = "Done.\n[[cite:S1]]\n[[cite:S2]]"

    result = finalize_citations(answer, sources, {"S1": "kb:aaa", "S2": "kb:bbb"})

    assert result["answer"] == "Done.\n[1]"


def test_finalize_citations_raises_on_hallucinated_source_id():
    sources = [make_source("aaa")]
    answer = "Made up [[cite:S99]]."

    with pytest.raises(ValueError, match="S99"):
        finalize_citations(answer, sources, {"S1": "kb:aaa"})


def test_finalize_citations_excludes_uncited_sources_from_public_list():
    sources = [make_source("aaa"), make_source("bbb")]
    answer = "Only cites [[cite:S1]]."

    result = finalize_citations(answer, sources, {"S1": "kb:aaa", "S2": "kb:bbb"})

    assert [p["chunk_id"] for d in result["sources"] for p in d["passages"]] == ["aaa"]
    assert [s["id"] for s in result["retrieved_sources"]] == ["aaa", "bbb"]


def test_finalize_citations_resets_stale_citation_id_from_previous_turn():
    stale_source = make_source("aaa", citation_id=1)
    sources = [stale_source]
    answer = "No citations this turn."

    result = finalize_citations(answer, sources, {"S1": "kb:aaa", "S2": "kb:bbb"})

    assert stale_source["citation_id"] is None
    assert result["sources"] == []


def test_finalize_citations_rejects_mapping_to_unretrieved_source():
    with pytest.raises(ValueError, match="S1"):
        finalize_citations(
            "Claim [[cite:S1]].",
            [make_source("aaa")],
            {"S1": "kb:missing"},
        )


def test_finalize_citations_no_citations_returns_answer_unchanged():
    sources = []
    answer = "I don't have information on that."

    result = finalize_citations(answer, sources, {})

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


def test_quoted_locations_keeps_only_the_quoted_lines(tmp_path, monkeypatch):
    import json

    from tekmiron import citations

    folder = tmp_path / "po"
    folder.mkdir()
    texts = ["Total (GBP):", "12,300.00", "check total"]
    cells = ["Item", "A", "Laptop, standard config", "10,200.00"]
    (folder / "document.json").write_text(json.dumps({
        "texts": [{"self_ref": f"#/texts/{i}", "text": t} for i, t in enumerate(texts)],
        "tables": [{"self_ref": "#/tables/0", "data": {"table_cells": [{"text": c} for c in cells]}}],
    }))
    monkeypatch.setattr(citations, "PROCESSED_DIR", tmp_path)
    source = {"source": "po.pdf", "locations": [{"self_ref": f"#/texts/{i}"} for i in range(3)]}

    kept = citations.quoted_locations(source, ["Total (GBP):\n12,300.00"])
    assert [loc["self_ref"] for loc in kept] == ["#/texts/0", "#/texts/1"]

    table = {**source, "locations": [*source["locations"], {"self_ref": "#/tables/0"}]}
    kept = citations.quoted_locations(table, ["Laptop, standard config, A = 10,200.00"])
    assert [loc["self_ref"] for loc in kept] == ["#/tables/0"]

    # Nothing matches, or the parsed document is missing: keep every location.
    assert citations.quoted_locations(source, ["unrelated words here"]) == source["locations"]
    missing = {**source, "source": "gone.pdf"}
    assert citations.quoted_locations(missing, ["Total (GBP):"]) == source["locations"]
