"""Validate, renumber, and format citations included in generated answers."""

import logging
import re

from ai_learning_project.errors import AnswerValidationError
from ai_learning_project.prompts import REFUSAL_SENTENCE
from ai_learning_project.sources import make_source_id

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


def finalize_answer(response, sources, ref_to_id):
    if response.status == "abstained":
        return finalize_citations(REFUSAL_SENTENCE, sources, ref_to_id)

    registry = {make_source_id(s["id"]): s for s in sources}
    paragraphs = []

    for block in response.blocks:
        if not block.text.strip():
            raise AnswerValidationError("Answer text must not be blank.")

        if "[[cite:" in block.text:
            raise AnswerValidationError("Answer text must not contain citation markers.")

        refs = []
        failed_refs = []

        for evidence in block.evidence:
            source = registry.get(ref_to_id.get(evidence.source_ref))

            if source is None:
                raise AnswerValidationError(f"Unknown source: {evidence.source_ref}")

            if not quote_in_source(evidence.quote, source.get("content") or ""):
                logger.warning(
                    "Quote mismatch %s: quote=%r source=%r",
                    evidence.source_ref, evidence.quote, (source.get("content") or "")[:500],
                )
                failed_refs.append(evidence.source_ref)
                continue

            if evidence.source_ref not in refs:
                refs.append(evidence.source_ref)

        # A block is kept if at least one of its quotes is real
        if not refs:
            raise AnswerValidationError(
                f"Quote does not match source: {failed_refs[0]}"
            )

        markers = " ".join(f"[[cite:{ref}]]" for ref in refs)
        paragraphs.append(f"{block.text} {markers}")

    return finalize_citations(
        "\n\n".join(paragraphs),
        sources,
        ref_to_id,
    )


def finalize_citations(
    answer: str,
    sources: list[dict],
    ref_to_id: dict[str, str],
) -> dict:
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
            document["passages"].append({
                "source_ref": ref,
                "chunk_id": source["id"],
                "content": source.get("content"),
                "locations": source.get("locations") or [],
            })

            for field in ("headings", "locations"):
                for value in source.get(field) or []:
                    if value not in document[field]:
                        document[field].append(value)

        return f"[{document['citation_id']}]"

    answer = CITATION_PATTERN.sub(replace_citation, answer)

    # Multiple chunks from one document can produce adjacent [1] [1].
    answer = re.sub(r"(\[\d+\])(?:[ \t]+\1)+", r"\1", answer)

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
