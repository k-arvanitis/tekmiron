"""Configure and expose the conversational agent and its runtime dependencies."""

import logging
from typing import NotRequired

import dotenv
import httpx
from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    ToolCallLimitMiddleware,
    after_agent,
    before_agent,
    before_model,
    wrap_model_call,
)
from langchain.agents.structured_output import ToolStrategy
from langchain.messages import AIMessage, HumanMessage, ToolMessage
from langchain_openrouter import ChatOpenRouter
from langgraph.checkpoint.memory import InMemorySaver
from openrouter.errors import OpenRouterError

from tekmiron.config import (
    AGENT_MODEL,
    AGENT_REASONING_EFFORT,
    EMPTY_REPLY_RETRIES,
    MODEL_CALL_LIMIT,
    SEARCH_CALL_LIMIT,
    SUFFICIENCY_ENABLED,
    TABLE_CALL_LIMIT,
)
from tekmiron.errors import AnswerGenerationError
from tekmiron.prompts import (
    AGENT_SYSTEM_PROMPT,
    INVALID_TOOL_CALL_NOTE,
    NO_TOOL_CALL_NOTE,
    SUFFICIENCY_NOTE,
)
from tekmiron.retrieval.retriever import search_summaries
from tekmiron.retrieval.sufficiency import is_sufficient
from tekmiron.schemas import AgentBlock
from tekmiron.sources import (
    CITABLE_TOOLS,
    collect_sources,
    format_sources_for_model,
    make_source_id,
)
from tekmiron.tools.excel import answer_from_tables
from tekmiron.tools.knowledge_base import search_knowledge_base
from tekmiron.tools.schemas import Access, groups_of

dotenv.load_dotenv()


logger = logging.getLogger(__name__)


HINT_LIMIT = 3  # sources listed per type (spreadsheets, documents)
HINT_CHARS = 150  # characters of each summary shown to the agent


class CitationState(AgentState):
    ref_to_id: NotRequired[dict[str, str]]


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
    groups = groups_of(runtime)
    sheets = search_summaries(
        question, limit=HINT_LIMIT, doc_type="excel_summary", groups=groups)
    docs = search_summaries(question, limit=HINT_LIMIT,
                            doc_type="document_summary", groups=groups)

    hint = (
        "Possibly relevant sources (use only to choose a tool; "
        "do not answer from this).\n\n"
        f"Spreadsheets:\n{_hint_lines(sheets)}\n\n"
        f"Documents:\n{_hint_lines(docs)}"
    )
    return {"messages": [{"role": "user", "content": hint}]}


@wrap_model_call
def retry_empty_reply(request, handler):
    for attempt in range(EMPTY_REPLY_RETRIES + 1):
        try:
            response = handler(request)
        except (OpenRouterError, httpx.TimeoutException) as error:
            # e.g. a one-off 400 "Provider returned error", or a read timeout (ns_crossdoc_11)
            if attempt == EMPTY_REPLY_RETRIES:
                raise
            logger.warning("Provider error, retrying", exc_info=True)
            # The only provider of the agent model sometimes refuses reasoning "none"
            if "Reasoning is mandatory" in f"{error} {getattr(error, 'body', '')}":
                request = request.override(
                    model_settings={**request.model_settings, "reasoning": {"effort": "low"}}
                )
            continue
        reply = next(
            (
                message
                for message in reversed(response.result)
                if isinstance(message, AIMessage)
            ),
            None,
        )

        # A turn must call a tool: AgentBlock is the only way to finish
        if reply is not None and reply.tool_calls:
            return response

        if attempt < EMPTY_REPLY_RETRIES:
            finish_reason = reply.response_metadata.get("finish_reason") if reply else None
            invalid_calls = reply.invalid_tool_calls if reply else []
            logger.warning(
                "Model reply without a tool call, retrying (finish_reason=%s): %.200r %s",
                finish_reason,
                reply.text if reply else None,
                [(call["name"], call["error"]) for call in invalid_calls],
            )
            # The thinking used the whole max_tokens budget. The same request would
            # think just as long at temperature 0, so retry with thinking off.
            # Only effort "none" does this for qwen3.6-flash; "enabled": False and
            # a reasoning max_tokens cap are ignored (checked 2026-11-04).
            if finish_reason == "length":
                request = request.override(
                    model_settings={**request.model_settings, "reasoning": {"effort": "none"}}
                )
            # At temperature 0 a plain re-call repeats the same text, so show the
            # model its reply and ask for AgentBlock. Not saved to the state.
            # The model called a tool but its arguments were not valid JSON, so the
            # call landed in invalid_tool_calls. Sending that reply back would show
            # the provider a tool call without a result, so only describe the error.
            if invalid_calls:
                request = request.override(
                    messages=[
                        *request.messages,
                        HumanMessage(INVALID_TOOL_CALL_NOTE.format(error=invalid_calls[0]["error"])),
                    ]
                )
            elif reply is not None and reply.text.strip():
                request = request.override(
                    messages=[*request.messages, reply, HumanMessage(NO_TOOL_CALL_NOTE)]
                )

    raise AnswerGenerationError(
        "Model returned no usable response after retries."
    )


@after_agent
def abstain_if_no_answer(state, runtime):
    """Say "not found" instead of failing when a turn ends without an answer.

    The model call limit is what ends a turn this way: the model keeps searching
    for something that is not in the documents and never submits AgentBlock.
    """
    if state.get("structured_response") is None:
        logger.warning("Turn ended without an answer, abstaining")
        return {"structured_response": AgentBlock(status="abstained", answer="", evidence=[])}
    return None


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


@before_model
def update_citation_sources(state: CitationState, runtime):
    ref_to_id = dict(state.get("ref_to_id", {}))
    id_to_ref = {
        original_id: ref
        for ref, original_id in ref_to_id.items()
    }

    next_number = max(
        (int(ref[1:]) for ref in ref_to_id),
        default=0,
    ) + 1

    updated_messages = []

    for message in state["messages"]:
        if not isinstance(message, ToolMessage):
            continue
        if message.name not in CITABLE_TOOLS:
            continue
        if message.status == "error":
            continue

        artifact = dict(message.artifact or {})

        if artifact.get("citation_labels_assigned"):
            continue

        sources = artifact.get("sources", [])
        formatted_blocks = []

        for source in sources:
            original_id = make_source_id(source["id"])

            if original_id not in id_to_ref:
                ref = f"S{next_number}"
                next_number += 1

                id_to_ref[original_id] = ref
                ref_to_id[ref] = original_id

            ref = id_to_ref[original_id]

            # Preserve the existing formatter's filename and source text.
            block = format_sources_for_model([source])
            block = block.replace(
                f'<source id="{original_id}"',
                f'<source id="{ref}"',
                1,
            )
            formatted_blocks.append(block)

        artifact["citation_labels_assigned"] = True

        body = "\n\n".join(formatted_blocks)
        content = body if message.name == "search_knowledge_base" else f"{message.content}\n\n{body}".strip(
        )

        updated_messages.append(
            message.model_copy(
                update={
                    "content": content,
                    "artifact": artifact,
                }
            )
        )

    if not updated_messages:
        return None

    return {
        "ref_to_id": ref_to_id,
        "messages": updated_messages,
    }


# Read-only on purpose: nothing the agent can call changes or deletes data.
AGENT_TOOLS = [search_knowledge_base, answer_from_tables]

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
        tools=AGENT_TOOLS,
        system_prompt=AGENT_SYSTEM_PROMPT,
        middleware=[
            add_source_hints,
            abstain_if_no_answer,
            retry_empty_reply,
            update_citation_sources,
            *([check_sufficiency] if SUFFICIENCY_ENABLED else []),
            ToolCallLimitMiddleware(
                tool_name="search_knowledge_base",
                run_limit=SEARCH_CALL_LIMIT,
                exit_behavior="continue",
            ),
            ToolCallLimitMiddleware(
                tool_name="answer_from_tables",
                run_limit=TABLE_CALL_LIMIT,
                exit_behavior="continue",
            ),
            ModelCallLimitMiddleware(
                run_limit=MODEL_CALL_LIMIT,
                exit_behavior="end",
            ),
        ],
        checkpointer=checkpointer,
        state_schema=CitationState,
        context_schema=Access,
        # Use tool calling to return the final answer in the AgentBlock schema.
        response_format=ToolStrategy(AgentBlock)
    )
except Exception:
    logger.exception("Failed to initialize agent with model %s", AGENT_MODEL)
    raise
