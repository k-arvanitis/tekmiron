"""Validate, renumber, and format citations included in generated answers."""

import json
import logging
import re
from functools import lru_cache
from pathlib import Path

from langchain_core.utils.json import parse_partial_json

from tekmiron.config import PROCESSED_DIR
from tekmiron.errors import AnswerValidationError
from tekmiron.prompts import REFUSAL_SENTENCE
from tekmiron.sources import make_source_id

logger = logging.getLogger(__name__)

# Internal citation markers are deliberately distinct from the numeric citations
# shown to users. The capture group contains the stable source ID.
CITATION_PATTERN = re.compile(r"\[\[cite:(S[1-9]\d*)\]\]")


MIN_ANCHOR_WORDS = 3  # a stitched quote needs at least one piece this long


def _words(text: str) -> str:
    """Lowercase words only: ignores whitespace, punctuation, markdown and brackets."""
    return " ".join(re.findall(r"\w+", text.lower()))


def quote_in_source(quote: str, content: str) -> bool:
    """Whether a quote appears in the source, comparing words, not exact characters.

    A quote that is not one contiguous passage (the model joined lines or sentences
    from different places) passes if every piece, split at line breaks and ellipses,
    appears on its own and at least one piece has 3+ words. A missing piece fails it.
    """
    haystack = f" {_words(content)} "
    whole = _words(quote)
    if not whole:
        return False
    if f" {whole} " in haystack:
        return True
    pieces = [p for p in map(_words, re.split(r"\n+|\.{3}|…", quote)) if p]
    return any(len(p.split()) >= MIN_ANCHOR_WORDS for p in pieces) and all(
        f" {p} " in haystack for p in pieces
    )


@lru_cache(maxsize=32)
def _item_texts(path: str, mtime: float) -> dict[str, str]:
    """Words of each text and table in a parsed document, by reference ("#/texts/9").

    `mtime` is only part of the cache key, so a re-ingested document is read again.
    """
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    texts = {item["self_ref"]: _words(item.get("text") or "") for item in document.get("texts", [])}
    for table in document.get("tables", []):
        cells = " ".join(cell["text"] for cell in table["data"]["table_cells"])
        texts[table["self_ref"]] = _words(cells)
    return texts


def quoted_locations(source: dict, quotes: list[str]) -> list[dict]:
    """The locations whose text the quotes use, so the viewer boxes the quoted lines only.

    Falls back to every location of the chunk when no location matches or the
    parsed document is missing.
    """
    locations = source.get("locations") or []
    path = PROCESSED_DIR / Path(source.get("source") or "").stem / "document.json"
    if not quotes or not locations or not path.is_file():
        return locations

    texts = _item_texts(str(path), path.stat().st_mtime)
    quoted = [_words(q) for q in quotes]

    def used(location: dict) -> bool:
        item = texts.get(location.get("self_ref"), "")
        # One-word items ("12", "A") would match almost any quote.
        if len(item.split()) < 2:
            return False
        # The item is a line inside the quote, or every quote word is in the item
        # (a table quote is written row by row, not in cell order).
        return any(
            f" {item} " in f" {q} " or set(q.split()) <= set(item.split()) for q in quoted
        )

    return [loc for loc in locations if used(loc)] or locations


def finalize_answer(response, sources, ref_to_id):
    if response.status != "answered":
        return finalize_citations(REFUSAL_SENTENCE, sources, ref_to_id)

    registry = {make_source_id(s["id"]): s for s in sources}
    verified = []
    failed = []
    quotes = {}

    for evidence in response.evidence:
        source = registry.get(ref_to_id.get(evidence.source_ref))

        if source is None:
            raise AnswerValidationError(f"Unknown source: {evidence.source_ref}")

        if not quote_in_source(evidence.quote, source.get("content") or ""):
            logger.warning(
                "Quote mismatch %s: quote=%r source=%r",
                evidence.source_ref, evidence.quote, (source.get("content") or "")[:500],
            )
            failed.append(evidence.source_ref)
            continue
        if evidence.source_ref not in verified:
            verified.append(evidence.source_ref)
        quotes.setdefault(evidence.source_ref, []).append(evidence.quote)

    # The answer is kept if at least one of its quotes is real
    if not verified:
        raise AnswerValidationError(f"Quote does not match source: {failed[0]}")

    # A marker without a real quote is removed, with the space before it.
    answer = re.sub(
        rf"\s*{CITATION_PATTERN.pattern}",
        lambda match: match.group(0) if match.group(1) in verified else "",
        response.answer,
    )

    # The model gave real quotes but no usable marker: cite them at the end.
    if not CITATION_PATTERN.search(answer):
        answer += " " + " ".join(f"[[cite:{ref}]]" for ref in verified)

    return {**finalize_citations(answer, sources, ref_to_id, quotes), "failed_quotes": failed}


def remove_markers(text: str) -> str:
    """The answer text without citation markers or the space before them."""
    return re.sub(rf"\s*{CITATION_PATTERN.pattern}", "", text)


def visible_answer(partial_args: str) -> str:
    """The answer text to show so far, from AgentBlock JSON that is still being generated."""
    try:
        answer = parse_partial_json(partial_args).get("answer") or ""
    except ValueError:
        return ""
    # A marker may still be arriving, so hold back a final "[" or an open "[[...",
    # and the space before it: "hours [[cite:S1]]." must show as "hours.".
    return re.sub(r"\[(\[[^\]]*\]?)?$", "", remove_markers(answer)).rstrip()


def finalize_citations(
    answer: str,
    sources: list[dict],
    ref_to_id: dict[str, str],
    quotes: dict[str, list[str]] | None = None,
) -> dict:
    """Number the cited sources; `quotes` (verified quotes per source ref) go on each passage."""
    registry = {make_source_id(s["id"]): s for s in sources}
    documents = {}

    for source in sources:
        source["citation_id"] = None

    def replace_citation(match: re.Match) -> str:
        ref = match.group(1)
        source_id = ref_to_id.get(ref)

        if source_id not in registry:
            raise AnswerValidationError(f"Unknown or unavailable source: {ref}")

        source = registry[source_id]
        # Group known filenames; keep unnamed chunks separate.
        document_key = (
            ("filename", source["source"])
            if source.get("source")
            else ("chunk", source_id)
        )

        if document_key not in documents:
            documents[document_key] = {
                "citation_id": len(documents) + 1,
                "source": source.get("source"),
                "headings": [],
                "locations": [],
                "passages": [],
            }

        document = documents[document_key]
        source["citation_id"] = document["citation_id"]

        if not any(p["source_ref"] == ref for p in document["passages"]):
            passage_quotes = (quotes or {}).get(ref, [])
            document["passages"].append({
                "source_ref": ref,
                "chunk_id": source["id"],
                "content": source.get("content"),
                "quotes": passage_quotes,
                "table": source.get("table"),
                "result": source.get("result"),
                "locations": quoted_locations(source, passage_quotes),
            })

            for value in source.get("headings") or []:
                if value not in document["headings"]:
                    document["headings"].append(value)
            for value in document["passages"][-1]["locations"]:
                if value not in document["locations"]:
                    document["locations"].append(value)

        return f"[{document['citation_id']}]"

    answer = CITATION_PATTERN.sub(replace_citation, answer)

    # Multiple chunks from one document can produce adjacent [1] [1] (also across lines).
    answer = re.sub(r"(\[\d+\])(?:\s*\1)+", r"\1", answer)

    return {
        "answer": answer,
        "sources": list(documents.values()),
        "retrieved_sources": sources,
    }


def format_source_reference(source: dict) -> str:
    """Format a cited source for terminal display."""

    citation_id = source["citation_id"]
    filename = source.get("source") or "Unknown source"

    page_numbers = sorted(
        {
            location["page_no"]
            for location in source.get("locations", [])
            if location.get("page_no") is not None
        }
    )

    headings = source.get("headings") or []
    heading = headings[-1] if headings else None

    details = []

    if len(page_numbers) == 1:
        details.append(f"p. {page_numbers[0]}")
    elif page_numbers:
        pages = ", ".join(str(page) for page in page_numbers)
        details.append(f"pp. {pages}")

    if heading:
        details.append(heading)

    reference = f"[{citation_id}] {filename}"

    if details:
        reference += f" — {', '.join(details)}"

    return reference
