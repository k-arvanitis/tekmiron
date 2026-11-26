import hashlib
import logging
import re
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID, uuid4

from langchain_core.callbacks import BaseCallbackHandler

from tekmiron.agent import agent
from tekmiron.answer_stream import answer_events
from tekmiron.citations import finalize_answer, finalize_citations
from tekmiron.config import AGENT_MODEL
from tekmiron.db import chats, documents, turn_log
from tekmiron.errors import AnswerGenerationError, AnswerValidationError
from tekmiron.prompts import (
    ACTION_REQUEST,
    AGENT_SYSTEM_PROMPT,
    DECLINE_REPLY,
    GREETING_REPLY,
)
from tekmiron.sources import CITABLE_TOOLS, collect_sources
from tekmiron.tools.schemas import Access
from tekmiron.verification import find_unsupported

logger = logging.getLogger(__name__)

# In the background: the check can take many seconds and the user must not wait for it.
answer_checks = ThreadPoolExecutor(max_workers=2)

IMAGE_MARKDOWN = re.compile(r"!\[[^\]]*\]\([^)]*\)")  # ![alt](url)

# Tells which prompt produced a turn in turn_log
PROMPT_VERSION = hashlib.sha1(AGENT_SYSTEM_PROMPT.encode()).hexdigest()[:8]


class CostHandler(BaseCallbackHandler):
    """Sum the OpenRouter cost (USD) and tokens of every model call in a turn, table tool included."""

    def __init__(self) -> None:
        self.usd: float | None = None
        self.tokens = {"input": 0, "output": 0, "total": 0}

    def on_llm_end(self, response, **kwargs) -> None:
        for generations in response.generations:
            for generation in generations:
                cost = generation.message.response_metadata.get("cost")
                if cost is not None:
                    self.usd = (self.usd or 0) + cost
                usage = getattr(generation.message, "usage_metadata", None) or {}
                self.tokens["input"] += usage.get("input_tokens", 0)
                self.tokens["output"] += usage.get("output_tokens", 0)
                self.tokens["total"] += usage.get("total_tokens", 0)


def _config(user_id: str, thread_id: str, cost: CostHandler) -> dict:
    # The agent memory is keyed by thread id alone, so scope it by user.
    # run_id becomes the LangSmith trace id, stored in turn_log so an admin can open the trace.
    return {
        "configurable": {"thread_id": f"{user_id}:{thread_id}"},
        "callbacks": [cost],
        "run_id": uuid4(),
    }


def _metrics(start: float, first_token: float | None, cost: CostHandler) -> dict:
    # The background answer check is not counted: the user does not wait for it.
    return {
        "latency_s": round(time.perf_counter() - start, 2),
        "first_token_s": first_token,
        "cost_usd": cost.usd,
    }


def _user_input(message: str) -> dict:
    return {"messages": [{"role": "user", "content": message}]}


def _log_answer_check(final_answer: dict, thread_id: str, turn_log_id: int | None = None) -> None:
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
    if turn_log_id is not None:
        try:
            turn_log.set_unsupported(turn_log_id, unsupported)
        except Exception:
            logger.exception("turn_log update failed for %s", thread_id)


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


def _finish_turn(
    result: dict, message: str, user_id: str, thread_id: str, metrics: dict | None = None
) -> dict[str, Any]:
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

    chats.add_turn(
        user_id, thread_id, message, final_answer["answer"], final_answer["sources"],
        metrics=metrics, rounds=final_answer.get("rounds"),
    )

    final_answer["status"] = response.status
    return final_answer


def _end_turn(
    user_id: str, thread_id: str, groups: list[str], start: float, cost: CostHandler,
    final: dict | None, error: BaseException | None, first_status: float | None = None,
    first_token: float | None = None, trace_id: UUID | None = None,
) -> None:
    """Save the turn's metrics, then start the background answer check.

    Runs for every attempted turn, also a failed or cancelled one. It never raises:
    a logging problem must not break the chat.
    """
    if final:
        status, error_type = final["status"], None
    else:
        error_type = type(error).__name__
        status = (
            "cancelled" if isinstance(error, GeneratorExit)
            else "validation_failed" if isinstance(error, AnswerValidationError)
            else "error"
        )
    rounds = final["rounds"] if final else None
    turn_log_id = None
    try:
        turn_log_id = turn_log.add({
            "user_id": user_id,
            "thread_id": thread_id,
            "groups": groups,
            "status": status,
            "error_type": error_type,
            "error_detail": str(error)[:300] if error else None,
            "latency_s": round(time.perf_counter() - start, 2),
            "first_status_s": first_status,
            "first_token_s": first_token,
            "cost_usd": cost.usd,
            "tokens": cost.tokens,
            "search_calls": sum(r["tool"] == "search_knowledge_base" for r in rounds) if rounds else 0,
            "rounds": rounds,
            "agent_model": AGENT_MODEL,
            "prompt_version": PROMPT_VERSION,
            "trace_id": trace_id,
        })
    except Exception:
        logger.exception("turn_log write failed for %s", thread_id)
    if final:
        answer_checks.submit(_log_answer_check, final, thread_id, turn_log_id)


def run_chat(
    message: str, user_id: str, thread_id: str, groups: list[str]
) -> dict[str, Any]:
    """Run one chat turn and return its answer and source information."""
    cost, start = CostHandler(), time.perf_counter()
    final = error = None
    config = _config(user_id, thread_id, cost)
    try:
        result = agent.invoke(_user_input(message), config=config, context=Access(groups))
        metrics = _metrics(start, None, cost)
        final = _finish_turn(result, message, user_id, thread_id, metrics)
    except Exception as e:
        error = e
        raise
    finally:
        _end_turn(user_id, thread_id, groups, start, cost, final, error, trace_id=config["run_id"])
    return {**final, "metrics": metrics}


def stream_chat(
    message: str, user_id: str, thread_id: str, groups: list[str]
) -> Iterator[dict[str, Any]]:
    """Run one chat turn, yielding status lines, answer tokens and the checked answer.

    Quotes are checked only after generation: tokens are a draft until the "final"
    event replaces them.
    """
    cost, start = CostHandler(), time.perf_counter()
    first_status = first_token = final = error = None
    config = _config(user_id, thread_id, cost)
    try:
        for event in answer_events(
            agent.stream(
                _user_input(message), config, context=Access(groups), stream_mode="messages"
            )
        ):
            elapsed = round(time.perf_counter() - start, 2)
            if event["type"] == "status" and first_status is None:
                first_status = elapsed
            if event["type"] == "token" and first_token is None:
                first_token = elapsed
            yield event
        state = agent.get_state(config).values
        metrics = _metrics(start, first_token, cost)
        final = _finish_turn(state, message, user_id, thread_id, metrics)
        yield {"type": "final", **final, "metrics": metrics}
    except BaseException as e:  # BaseException: a client that disconnects raises GeneratorExit here
        error = e
        raise
    finally:
        _end_turn(
            user_id, thread_id, groups, start, cost, final, error, first_status, first_token,
            config["run_id"],
        )


def delete_conversation(user_id: str, thread_id: str) -> bool:
    """Delete a chat's agent memory and history; False if the chat is unknown."""
    if not chats.get_turns(user_id, thread_id):
        return False
    # History goes last: if this fails, the chat still exists to retry from.
    agent.checkpointer.delete_thread(f"{user_id}:{thread_id}")
    chats.delete_turns(user_id, thread_id)
    return True
