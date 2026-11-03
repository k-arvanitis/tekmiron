"""Text2SQL tool over the spreadsheet tables."""

import json
import re

import dotenv
import duckdb
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_openrouter import ChatOpenRouter

from ai_learning_project.config import EXCEL_TOOL_MODEL, MAX_SQL_ROWS, PROCESSED_DIR
from ai_learning_project.prompts import EXCEL_SQL_AGENT_PROMPT
from ai_learning_project.retrieval.duckdb_store import (
    describe_table,
    load_tables,
    table_name,
)
from ai_learning_project.retrieval.retriever import search_summaries
from ai_learning_project.sources import build_table_sources
from ai_learning_project.tools.schemas import TableArtifact

dotenv.load_dotenv()
con = load_tables()

TABLES = {
    table_name(p.parent.parent.name, p.parent.name): (p.parent.parent.name, p.parent.name)
    for p in PROCESSED_DIR.glob("*/*/cleaned.csv")
}


@tool
def run_sql(
    sql: str,
) -> str:
    """Run one read-only DuckDB SELECT/WITH query on the spreadsheet tables."""

    sql = sql.strip().rstrip(";")
    if ";" in sql or not re.match(r"(select|with)\b", sql, re.IGNORECASE):
        return "Only a single SELECT or WITH query is allowed."
    try:
        rows = con.execute(sql).fetchmany(MAX_SQL_ROWS)
    except duckdb.Error as e:
        return f"SQL error: {e}"
    return str(rows) if rows else "0 rows"


def search_tables(query: str, limit: int = 5) -> list[str]:
    retrieved_summaries = search_summaries(
        query=query, limit=limit, doc_type="excel_summary"
    )

    tables = []

    for r in retrieved_summaries:
        document_name = r.payload["document_name"]
        sheet_name = r.payload["sheet_name"]

        sheet_dir = PROCESSED_DIR / document_name / sheet_name

        name = table_name(document_name, sheet_name)

        meta_path = sheet_dir / "metadata.json"
        description = json.loads(meta_path.read_text())["table_description"]

        tables.append(
            f"{describe_table(con, name)}\nDescription: {description}")

    return tables


@tool(response_format="content_and_artifact")
def answer_from_tables(question: str) -> tuple[str, dict]:
    """
    Answer a question about spreadsheet data (exact lookups, counts, sums,
    comparisons) by querying the tables with SQL. Returns a short answer.
    """
    tables = search_tables(question)
    agent = create_agent(
        model=ChatOpenRouter(model=EXCEL_TOOL_MODEL, temperature=0),
        tools=[run_sql],
        system_prompt=EXCEL_SQL_AGENT_PROMPT.format(
            tables="\n\n".join(tables)),
    )
    messages = agent.invoke({"messages": [("user", question)]})["messages"]
    answer = messages[-1].content
    sql_queries = [
        tc["args"]["sql"] for m in messages if m.type == "ai" for tc in m.tool_calls
    ]

    tool_results = [m.content for m in messages if m.type == "tool"]

    artifact = TableArtifact(
        tables=tables,
        sql_queries=sql_queries,
        tool_results=tool_results,
        sources=build_table_sources(sql_queries, tool_results, TABLES),
    ).model_dump()

    return answer, artifact
