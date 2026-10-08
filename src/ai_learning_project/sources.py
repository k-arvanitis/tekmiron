"""Create, format, and collect source records used for grounded answers."""

from langchain.messages import ToolMessage


def make_source_id(point_id: object) -> str:
    """Return the model-facing ID for a knowledge-base chunk."""
    return f"kb:{point_id}"


def format_sources_for_model(sources: list[dict]) -> str:
    """Render chunk text with stable IDs for use in the generation prompt.

    The file name is included next to the ID so the model can tell apart chunks
    from near-identical documents (for example the 2025 and 2026 versions of one
    policy). Without it the model cannot attribute a snippet to a document, so it
    re-searches and reasons at length on comparison questions. Score and location
    metadata remain in the source records and are attached after generation.
    """
    return "\n\n".join(
        (f"{_source_open_tag(source)}\n{source.get('content', '')}\n</source>")
        for source in sources
    )


def _source_open_tag(source: dict) -> str:
    tag = f'<source id="{make_source_id(source["id"])}"'
    if source.get("source"):
        tag += f' file="{source["source"]}"'
    return tag + ">"


def collect_sources(messages) -> list[dict]:
    """Collect and deduplicate sources returned by knowledge-base tool calls."""

    source_registry = {}

    for message in messages:
        if not isinstance(message, ToolMessage):
            continue

        if message.name != "search_knowledge_base":
            continue

        artifact = message.artifact or {}

        for source in artifact.get("sources", []):
            # An agent may retrieve the same chunk in multiple searches
            source_id = make_source_id(source["id"])
            source_registry.setdefault(source_id, source)

    return list(source_registry.values())
