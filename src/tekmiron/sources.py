"""Create, format, and collect source records used for grounded answers."""

from uuid import NAMESPACE_URL, uuid5

from langchain.messages import ToolMessage

from tekmiron.retrieval.duckdb_store import query_result, used_rows
from tekmiron.schemas import Source

CITABLE_TOOLS = ("search_knowledge_base", "answer_from_tables")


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
    if source.get("issued"):
        tag += f' issued="{source["issued"]}"'
    return tag + ">"


def collect_sources(messages) -> list[dict]:
    """Collect and deduplicate sources returned by knowledge-base tool calls."""

    source_registry = {}

    for message in messages:
        if not isinstance(message, ToolMessage):
            continue

        if message.name not in CITABLE_TOOLS:
            continue

        artifact = message.artifact or {}

        for source in artifact.get("sources", []):
            # An agent may retrieve the same chunk in multiple searches
            source_id = source["id"]
            source_registry.setdefault(source_id, source)

    return list(source_registry.values())


def build_table_sources(sql_queries, tool_results, tables, con=None) -> list[dict]:
    """One citable source per successful query: the SQL and its raw result.

    With the DuckDB connection, a simple lookup also carries the rows it read."""
    sources = []
    for sql, result in zip(sql_queries, tool_results):
        if result.startswith(("SQL error", "Only a single", "0 rows")):
            continue
        # ponytail: first table named in the SQL; a join cites only that one
        table, (file, sheet) = next(
            ((t, v) for t, v in tables.items() if t in sql), (None, (None, None)))
        rows = used_rows(con, sql, table) if con and table else None
        result_table = query_result(con, sql) if con else None
        content = f"SQL: {sql}\nResult: {result}"
        sources.append(
            Source(
                retrieval_rank=len(sources) + 1,
                id=str(uuid5(NAMESPACE_URL, content)),
                content=content,
                source=file,
                headings=[sheet] if sheet else None,
                table=rows,
                result=result_table,
            ).model_dump()
        )
    return sources
