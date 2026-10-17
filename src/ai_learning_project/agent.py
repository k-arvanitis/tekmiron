"""Configure and expose the conversational agent and its runtime dependencies."""

import logging

import dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import (
    ToolCallLimitMiddleware,
    before_agent,
    before_model,
    wrap_model_call,
)
from langchain_openrouter import ChatOpenRouter
from langgraph.checkpoint.memory import InMemorySaver

from ai_learning_project.config import (
    AGENT_MODEL,
    AGENT_REASONING_EFFORT,
    EMPTY_REPLY_RETRIES,
    SEARCH_CALL_LIMIT,
    SUFFICIENCY_ENABLED,
)
from ai_learning_project.prompts import AGENT_SYSTEM_PROMPT, SUFFICIENCY_NOTE
from ai_learning_project.retrieval.retriever import search_summaries
from ai_learning_project.retrieval.sufficiency import is_sufficient
from ai_learning_project.sources import collect_sources
from ai_learning_project.tools.excel import answer_from_tables
from ai_learning_project.tools.knowledge_base import search_knowledge_base

dotenv.load_dotenv()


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
    sheets = search_summaries(
        question, limit=HINT_LIMIT, doc_type="excel_summary")
    docs = search_summaries(question, limit=HINT_LIMIT,
                            doc_type="document_summary")

    hint = (
        "Possibly relevant sources (use only to choose a tool; "
        "do not answer from this).\n\n"
        f"Spreadsheets:\n{_hint_lines(sheets)}\n\n"
        f"Documents:\n{_hint_lines(docs)}"
    )
    return {"messages": [{"role": "user", "content": hint}]}


@wrap_model_call
def retry_empty_reply(request, handler):
    """Call the model again when it returns neither text nor a tool call.

    max_retries on the model only covers API errors. An empty reply is a successful
    response (e.g. finish_reason "length" after the thinking used the whole budget),
    so it needs its own retry. Retrying here, not in the graph, keeps the empty
    message out of the conversation history.
    """
    for _ in range(EMPTY_REPLY_RETRIES):
        response = handler(request)
        reply = response.result[-1]
        if reply.tool_calls or reply.text.strip():
            return response
        logger.warning("Empty model reply, retrying")
    return handler(request)


HINT_PREFIX = "Possibly relevant sources"


@before_model
def check_sufficiency(state, runtime):
    """Once per step, after all tool calls finish: grade the evidence gathered so far."""
    messages = state["messages"]
    trailing = []
    for m in reversed(messages):
        if m.type != "tool":
            break
        trailing.append(m)
    new = [m for m in reversed(trailing)
           if m.name == "search_knowledge_base" and m.status != "error"]
    if not new:
        return None
    try:
        question = next(
            m.content for m in reversed(messages)
            if m.type == "human" and not m.content.startswith(HINT_PREFIX)
        )
        sources = collect_sources(messages)
        chunks = [f"File: {s['source']}\n{s['content']}" for s in sources]
        sufficient, p = is_sufficient(question, chunks)
    except Exception:
        logger.exception(
            "Sufficiency check failed, passing the result through")
        return None
    logger.info("Sufficiency p=%.2f sufficient=%s searches=%d",
                p, sufficient, len(new))
    tag = {"sufficiency": {"sufficient": sufficient, "p": p}}
    updated = [m.model_copy(update={"additional_kwargs": {**m.additional_kwargs, **tag}})
               for m in new]
    if not sufficient:
        updated[-1] = updated[-1].model_copy(
            update={"content": f"{updated[-1].content}\n\n{SUFFICIENCY_NOTE}"})
    return {"messages": updated}


try:
    model = ChatOpenRouter(
        # max_tokens also covers the model's reasoning text. At 2048 a long
        # reasoning pass used the whole budget (finish_reason "length") and the
        # reply came back empty, so leave room for the answer after the thinking.
        model=AGENT_MODEL,
        temperature=0,
        max_tokens=8192,
        max_retries=2,
        reasoning={
            "effort": AGENT_REASONING_EFFORT} if AGENT_REASONING_EFFORT else None,
    )

    checkpointer = InMemorySaver()

    agent = create_agent(
        model=model,
        tools=[search_knowledge_base, answer_from_tables],
        system_prompt=AGENT_SYSTEM_PROMPT,
        middleware=[
            add_source_hints,
            retry_empty_reply,
            *([check_sufficiency] if SUFFICIENCY_ENABLED else []),
            ToolCallLimitMiddleware(
                tool_name="search_knowledge_base",
                run_limit=SEARCH_CALL_LIMIT,
                exit_behavior="continue",
            ),
        ],
        checkpointer=checkpointer,
    )
except Exception:
    logger.exception("Failed to initialize agent with model %s", AGENT_MODEL)
    raise
