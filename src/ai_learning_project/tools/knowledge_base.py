"""Knowledge-base tool available to the agent."""

from langchain.tools import ToolRuntime, tool

from ai_learning_project.retrieval.retriever import retrieve
from ai_learning_project.schemas import Source, SourceLocation
from ai_learning_project.sources import format_sources_for_model
from ai_learning_project.tools.schemas import KnowledgeBaseArtifact, groups_of


def build_knowledge_base_sources(retrieved_chunks) -> list[dict]:
    """Convert Qdrant ScoredPoints into plain-dict source records.

    Used both to give the model citable context and as the raw
    'sources' artifact returned to the API/frontend for citation UI.
    """
    sources = []

    for i, retrieved_chunk in enumerate(retrieved_chunks, start=1):
        # Work with plain dictionaries so the source records can be serialized
        # without exposing Qdrant model objects to downstream code.
        point = retrieved_chunk.model_dump()

        payload = point.get("payload", {})
        meta = payload.get("meta", {})

        source = Source(
            # Filled in later, once the model's answer shows which sources it actually cited.
            citation_id=None,
            # Retrieval rank is useful for diagnostics. It is not a citation ID
            # because the displayed numbering depends on first use in the answer.
            retrieval_rank=i,
            id=point.get("id"),
            score=point.get("score"),
            content=payload.get("content"),
            source=meta.get("origin", {}).get("filename"),
            issued=payload.get("issued"),
            headings=meta.get("headings"),
        )

        # A chunk may contain several document items, and each item may have one
        # or more provenance entries (for example, page and bounding-box data).
        for item in meta.get("doc_items", []):
            for prov in item.get("prov", []):
                source.locations.append(
                    SourceLocation(
                        self_ref=item.get("self_ref"),
                        label=item.get("label"),
                        page_no=prov.get("page_no"),
                        bbox=prov.get("bbox"),
                        charspan=prov.get("charspan"),
                    )
                )

        sources.append(source.model_dump())

    return sources


@tool(response_format="content_and_artifact")
def search_knowledge_base(query: str, runtime: ToolRuntime = None) -> tuple[str, dict]:
    """Search the knowledge base for evidence relevant to the user's question."""

    retrieved_chunks = retrieve(query, groups=groups_of(runtime))

    sources = build_knowledge_base_sources(retrieved_chunks)

    # new formatted sources
    formatted_sources = format_sources_for_model(sources)

    artifact = KnowledgeBaseArtifact(
        sources=sources).model_dump()

    return formatted_sources, artifact
