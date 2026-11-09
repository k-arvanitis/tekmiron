"""Turn the agent's streamed model output into events for the user."""

from collections.abc import Iterable, Iterator

from ai_learning_project.citations import visible_answer

TOOL_STATUS = {
    "search_knowledge_base": "Searching documents...",
    "answer_from_tables": "Querying spreadsheets...",
}


def answer_events(chunks: Iterable[tuple]) -> Iterator[dict]:
    """Yield status, reset and token events from agent.stream(stream_mode="messages").

    The answer arrives as the JSON arguments of the AgentBlock tool call, so its text
    is read out of that JSON as it grows.
    """
    writing_answer = False
    arguments = ""
    sent = ""

    for chunk, metadata in chunks:
        # The table tool calls a model of its own: only the agent's model counts.
        if metadata.get("langgraph_node") != "model":
            continue

        for call in getattr(chunk, "tool_call_chunks", []):
            name = call.get("name")
            if name:
                writing_answer = name == "AgentBlock"
            if name in TOOL_STATUS:
                yield {"type": "status", "text": TOOL_STATUS[name]}
            if name == "AgentBlock":
                # A second AgentBlock means a retry: the client drops its draft.
                if sent:
                    yield {"type": "reset"}
                arguments = ""
                sent = ""

            if writing_answer:
                arguments += call.get("args") or ""
                visible = visible_answer(arguments)
                if len(visible) > len(sent):
                    yield {"type": "token", "text": visible[len(sent):]}
                    sent = visible
