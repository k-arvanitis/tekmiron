import logging
import re
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from ai_learning_project.agent import agent
from ai_learning_project.answer_stream import answer_events
from ai_learning_project.citations import finalize_answer, finalize_citations
from ai_learning_project.db import chats, documents
from ai_learning_project.errors import AnswerGenerationError
from ai_learning_project.prompts import ACTION_REQUEST, DECLINE_REPLY, GREETING_REPLY
from ai_learning_project.sources import CITABLE_TOOLS, collect_sources
from ai_learning_project.tools.schemas import Access
from ai_learning_project.verification import find_unsupported

logger = logging.getLogger(__name__)

# In the background: the check can take many seconds and the user must not wait for it.
answer_checks = ThreadPoolExecutor(max_workers=2)

IMAGE_MARKDOWN = re.compile(r"!\[[^\]]*\]\([^)]*\)")  # ![alt](url)


class CostHandler(BaseCallbackHandler):
    """Sum the OpenRouter cost (USD) of every model call in a turn, table tool included."""

    def __init__(self) -> None:
        self.usd: float | None = None

    def on_llm_end(self, response, **kwargs) -> None:
        for generations in response.generations:
            for generation in generations:
                cost = generation.message.response_metadata.get("cost")
                if cost is not None:
                    self.usd = (self.usd or 0) + cost


def _config(user_id: str, thread_id: str, cost: CostHandler) -> dict:
    # The agent memory is keyed by thread id alone, so scope it by user.
    return {"configurable": {"thread_id": f"{user_id}:{thread_id}"}, "callbacks": [cost]}


def _metrics(start: float, first_token: float | None, cost: CostHandler) -> dict:
    # The background answer check is not counted: the user does not wait for it.
    return {
        "latency_s": round(time.perf_counter() - start, 2),
        "first_token_s": first_token,
        "cost_usd": cost.usd,
    }


def _user_input(message: str) -> dict:
    return {"messages": [{"role": "user", "content": message}]}


def _log_answer_check(final_answer: dict, thread_id: str) -> None:
    """Log only for now: measure the check on real answers before it changes any."""
    try:
        unsupported = find_unsupported(final_answer)
    except Exception:
        logger.exception("Answer check failed for %s", thread_id)
        return
    if unsupported:
        logger.warning("Unsupported sentences in %s: %s", thread_id, unsupported)
    else:
        logger.info("All sentences supported in %s", thread_id)


def _used_tool_this_turn(messages: list) -> bool:
    """Memory holds earlier turns, so look only after the last human message.

    The final answer is itself a tool call (AgentBlock), which does not count.
    """
    last_human = max(i for i, m in enumerate(messages) if m.type == "human")
    return any(m.type == "tool" and m.name != "AgentBlock" for m in messages[last_human:])


def rounds_this_turn(messages: list, cited_ids: set[str], document_ids: dict) -> list[dict]:
    """Each search the agent ran this turn: what it asked and every chunk it got back.

    No passage text, to keep the event small; a table hit keeps its SQL and result.
    """
    last_human = max(i for i, m in enumerate(messages) if m.type == "human")
    args = {c["id"]: c["args"] for m in messages[last_human:] if m.type == "ai" for c in m.tool_calls}
    rounds = []
    for m in messages[last_human:]:
        if m.type != "tool" or m.name not in CITABLE_TOOLS:
            continue
        hits = [
            {
                "chunk_id": str(s["id"]),
                "document_id": document_ids.get(s.get("source")),
                "source": s.get("source"),
                "page_no": next((loc["page_no"] for loc in s.get("locations") or []), None),
                "score": s.get("score"),
                "cited": str(s["id"]) in cited_ids,
                "sql": s.get("content") if m.name == "answer_from_tables" else None,
            }
            for s in (m.artifact or {}).get("sources", [])
        ]
        rounds.append({"tool": m.name, "args": args.get(m.tool_call_id, {}), "hits": hits})
    return rounds


def _finish_turn(result: dict, message: str, user_id: str, thread_id: str) -> dict[str, Any]:
    """Check the agent's final state, save the turn and return its answer and sources."""
    response = result.get("structured_response")
    if response is None:
        raise AnswerGenerationError("Agent did not return a structured response.")

    retrieved_sources = collect_sources(result["messages"])

    final_answer = finalize_answer(
        response=response,
        sources=retrieved_sources,
        ref_to_id=result.get("ref_to_id", {}),
    )
    if response.status != "answered" and not _used_tool_this_turn(result["messages"]):
        declined = response.status == "declined" or ACTION_REQUEST.search(message)
        final_answer = finalize_citations(DECLINE_REPLY if declined else GREETING_REPLY, [], {})

    # A markdown image is fetched by whatever shows the answer, which can leak data in its URL.
    final_answer["answer"] = IMAGE_MARKDOWN.sub("", final_answer["answer"]).strip()

    # Knowledge-base sources carry the file name, table sources the document name.
    ids = {}
    for row in documents.list_all():
        ids[row["file_name"]] = ids[row["name"]] = row["id"]
    for source in final_answer["sources"]:
        source["document_id"] = ids.get(source["source"])

    cited = {str(p["chunk_id"]) for s in final_answer["sources"] for p in s["passages"]}
    final_answer["rounds"] = rounds_this_turn(result["messages"], cited, ids)

    answer_checks.submit(_log_answer_check, final_answer, thread_id)

    chats.add_turn(user_id, thread_id, message, final_answer["answer"], final_answer["sources"])

    return final_answer


def run_chat(
    message: str, user_id: str, thread_id: str, groups: list[str]
) -> dict[str, Any]:
    """Run one chat turn and return its answer and source information."""
    cost, start = CostHandler(), time.perf_counter()
    result = agent.invoke(
        _user_input(message), config=_config(user_id, thread_id, cost), context=Access(groups)
    )
    final = _finish_turn(result, message, user_id, thread_id)
    return {**final, "metrics": _metrics(start, None, cost)}


def stream_chat(
    message: str, user_id: str, thread_id: str, groups: list[str]
) -> Iterator[dict[str, Any]]:
    """Run one chat turn, yielding status lines, answer tokens and the checked answer.

    Quotes are checked only after generation: tokens are a draft until the "final"
    event replaces them.
    """
    cost, start, first_token = CostHandler(), time.perf_counter(), None
    config = _config(user_id, thread_id, cost)
    for event in answer_events(
        agent.stream(
            _user_input(message), config, context=Access(groups), stream_mode="messages"
        )
    ):
        if event["type"] == "token" and first_token is None:
            first_token = round(time.perf_counter() - start, 2)
        yield event
    state = agent.get_state(config).values
    final = _finish_turn(state, message, user_id, thread_id)
    yield {"type": "final", **final, "metrics": _metrics(start, first_token, cost)}


def delete_conversation(user_id: str, thread_id: str) -> bool:
    """Delete a chat's agent memory and history; False if the chat is unknown."""
    if not chats.get_turns(user_id, thread_id):
        return False
    # History goes last: if this fails, the chat still exists to retry from.
    agent.checkpointer.delete_thread(f"{user_id}:{thread_id}")
    chats.delete_turns(user_id, thread_id)
    return True
