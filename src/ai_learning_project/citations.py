"""Validate, renumber, and format citations included in generated answers."""

import re

from ai_learning_project.sources import make_source_id

# Internal citation markers are deliberately distinct from the numeric citations
# shown to users. The capture group contains the stable source ID.
CITATION_PATTERN = re.compile(r"\[\[cite:([^\[\]]+)\]\]")


def finalize_citations(answer: str, sources: list[dict]) -> dict:
    """Validate source references and assign display numbers by first use."""

    # The registry is both an allow-list for model-generated IDs and a direct
    # route back to the metadata associated with each retrieved chunk.
    source_registry = {make_source_id(source["id"]): source for source in sources}

    # Sources are shared dict objects that can be re-collected across turns in
    # the same conversation (see collect_sources). Reset any citation_id left
    # over from a previous turn before recomputing it for this one.
    for source in sources:
        source["citation_id"] = None

    cited_source_ids = CITATION_PATTERN.findall(answer)

    invalid_source_ids = {
        source_id for source_id in cited_source_ids if source_id not in source_registry
    }

    # Never turn an invented model reference into a valid-looking citation.
    if invalid_source_ids:
        raise ValueError(
            f"Answer contains invalid source IDs: {sorted(invalid_source_ids)}"
        )

    citation_remap = {}

    def replace_citation(match: re.Match) -> str:
        """Replace one internal source marker with its display citation."""
        source_id = match.group(1)

        # ``sub`` visits matches from left to right, so assigning a number on
        # first encounter gives citations their order of appearance.
        if source_id not in citation_remap:
            citation_remap[source_id] = len(citation_remap) + 1

        citation_number = citation_remap[source_id]

        return f"[{citation_number}]"

    answer = CITATION_PATTERN.sub(replace_citation, answer)

    for source_id, citation_number in citation_remap.items():
        source_registry[source_id]["citation_id"] = citation_number

    # Exclude retrieved-but-unused chunks from the public source list while
    # retaining all of them below for retrieval diagnostics.
    cited_sources = sorted(
        (source for source in sources if source["citation_id"] is not None),
        key=lambda source: source["citation_id"],
    )

    return {"answer": answer, "sources": cited_sources, "retrieved_sources": sources}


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
