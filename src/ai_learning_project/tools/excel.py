"""Text2SQL tool over the spreadsheet tables."""

import json
import re
import threading

import dotenv
import duckdb
from langchain.agents import create_agent
from langchain.tools import ToolRuntime, tool
from langchain_openrouter import ChatOpenRouter

from ai_learning_project.config import (
    EXCEL_TOOL_MODEL,
    MAX_SQL_ROWS,
    PROCESSED_DIR,
    SQL_TIMEOUT_S,
)
from ai_learning_project.prompts import EXCEL_SQL_AGENT_PROMPT
from ai_learning_project.retrieval.duckdb_store import (
    describe_table,
    load_tables,
    table_name,
)
from ai_learning_project.retrieval.retriever import search_summaries
from ai_learning_project.sources import build_table_sources
from ai_learning_project.tools.schemas import TableArtifact, groups_of

dotenv.load_dotenv()


def make_run_sql(con: duckdb.DuckDBPyConnection):
    """Build a run_sql tool bound to one call's connection."""

    @tool
    def run_sql(sql: str) -> str:
        """Run one read-only DuckDB SELECT/WITH query on the spreadsheet tables."""
        sql = sql.strip().rstrip(";")
        if ";" in sql or not re.match(r"(select|with)\b", sql, re.IGNORECASE):
            return "Only a single SELECT or WITH query is allowed."
        timer = threading.Timer(SQL_TIMEOUT_S, con.interrupt)
        timer.start()
        try:
            rows = con.execute(sql).fetchmany(MAX_SQL_ROWS)
        except duckdb.Error as e:
            return f"SQL error: {e}"
        finally:
            timer.cancel()
        return str(rows) if rows else "0 rows"

    return run_sql


def search_tables(query: str, limit: int = 5, groups: list[str] | None = None) -> dict[str, tuple[str, str]]:
    hits = search_summaries(query=query, limit=limit, doc_type="excel_summary", groups=groups)

    return {
        table_name(h.payload["document_name"], h.payload["sheet_name"]):
            (h.payload["document_name"], h.payload["sheet_name"])
        for h in hits
    }


@tool(response_format="content_and_artifact")
def answer_from_tables(question: str, runtime: ToolRuntime = None) -> tuple[str, dict]:
    """
    Answer a question about spreadsheet data (exact lookups, counts, sums,
    comparisons) by querying the tables with SQL. Returns a short answer.
    """
    sheets = search_tables(question, groups=groups_of(runtime))
    if not sheets:
        return "No spreadsheet data found.", TableArtifact(
            tables=[], sql_queries=[], tool_results=[], sources=[]
        ).model_dump()

    con = load_tables(sheets)

    tables = [
        f"{describe_table(con, name)}\nDescription: "
        f"{json.loads((PROCESSED_DIR / doc / sheet / 'metadata.json').read_text())['table_description']}"
        for name, (doc, sheet) in sheets.items()
    ]

    agent = create_agent(
        model=ChatOpenRouter(model=EXCEL_TOOL_MODEL, temperature=0),
        tools=[make_run_sql(con)],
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
        sources=build_table_sources(sql_queries, tool_results, sheets),
    ).model_dump()

    return answer, artifact
