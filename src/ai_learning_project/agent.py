"""Configure and expose the conversational agent and its runtime dependencies."""

import dotenv

dotenv.load_dotenv()

import logging

from langchain.agents import create_agent
from langchain.agents.middleware import before_agent
from langchain_openrouter import ChatOpenRouter
from langgraph.checkpoint.memory import InMemorySaver

from ai_learning_project.config import AGENT_MODEL
from ai_learning_project.prompts import AGENT_SYSTEM_PROMPT
from ai_learning_project.retrieval.retriever import search_summaries
from ai_learning_project.tools.excel import answer_from_tables
from ai_learning_project.tools.knowledge_base import search_knowledge_base

logger = logging.getLogger(__name__)


HINT_LIMIT = 3  # sources listed per type (spreadsheets, documents)
HINT_CHARS = 150  # characters of each summary shown to the agent


def _hint_lines(points) -> str:
    lines = []
    for point in points:
        payload = point.payload
        name = payload["document_name"]
        if payload.get("sheet_name"):
            name += f" / {payload['sheet_name']}"
        lines.append(f"- {name}: {payload['content'][:HINT_CHARS]}...")
    return "\n".join(lines)


@before_agent
def add_source_hints(state, runtime):
    """Tell the agent which spreadsheets and documents look relevant to the question.

    The agent only knows its tool descriptions, so a question about numbers in a
    scanned invoice or a chart can look like a spreadsheet question and go to the
    wrong tool first. This runs once per invoke, in code, before the model's first
    call, so the hint is always there and costs no extra model call. Spreadsheets
    and documents are searched separately: one mixed search returns mostly
    documents even for a spreadsheet question, because ranks are not comparable
    across the two types. Summaries are cut short so the agent routes on the hint
    but still has to call a tool to get the answer.

    The hint is appended to the conversation, so in a long chat the hints
    accumulate in the history.
    """
    question = state["messages"][-1].content
    sheets = search_summaries(question, limit=HINT_LIMIT, doc_type="excel_summary")
    docs = search_summaries(question, limit=HINT_LIMIT, doc_type="document_summary")

    hint = (
        "Possibly relevant sources (use only to choose a tool; "
        "do not answer from this).\n\n"
        f"Spreadsheets:\n{_hint_lines(sheets)}\n\n"
        f"Documents:\n{_hint_lines(docs)}"
    )
    return {"messages": [{"role": "user", "content": hint}]}


try:
    model = ChatOpenRouter(
        # max_tokens also covers the model's reasoning text. At 2048 a long
        # reasoning pass used the whole budget (finish_reason "length") and the
        # reply came back empty, so leave room for the answer after the thinking.
        model=AGENT_MODEL,
        temperature=0,
        max_tokens=8192,
        max_retries=2,
    )

    checkpointer = InMemorySaver()

    # ponytail: in-memory checkpointer, swap for a Postgres/Redis-backed saver
    # if this ever runs multi-worker or needs to survive restarts.
    agent = create_agent(
        model=model,
        tools=[search_knowledge_base, answer_from_tables],
        system_prompt=AGENT_SYSTEM_PROMPT,
        middleware=[add_source_hints],
        checkpointer=checkpointer,
    )
except Exception:
    logger.exception("Failed to initialize agent with model %s", AGENT_MODEL)
    raise
