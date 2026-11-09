"""Check run_chat error mapping without initializing the real agent."""

import importlib
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest
from langchain_core.messages import ToolMessage

from ai_learning_project.db import chats
from ai_learning_project.errors import AnswerGenerationError, AnswerValidationError
from ai_learning_project.schemas import AgentBlock, Evidence


@pytest.fixture
def chat(monkeypatch):
    fake = ModuleType("ai_learning_project.agent")
    fake.agent = Mock()
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    monkeypatch.delitem(sys.modules, "ai_learning_project.services.chat", raising=False)
    for function in ("add_turn", "get_turns", "delete_turns"):
        monkeypatch.setattr(chats, function, Mock())
    return importlib.import_module("ai_learning_project.services.chat"), fake.agent


def test_missing_structured_response_raises(chat):
    service, agent = chat
    agent.invoke.return_value = {"messages": []}

    with pytest.raises(AnswerGenerationError):
        service.run_chat("A question", "thread-1")
    chats.add_turn.assert_not_called()


def test_answered_turn_is_saved_as_the_user_saw_it(chat):
    service, agent = chat
    agent.invoke.return_value = {
        "messages": [],
        "structured_response": AgentBlock(status="abstained", answer="", evidence=[]),
    }

    result = service.run_chat("A question", "thread-1")

    chats.add_turn.assert_called_once_with(
        "thread-1", "A question", result["answer"], result["sources"]
    )


def test_delete_removes_agent_memory_then_history(chat):
    service, agent = chat
    chats.get_turns.return_value = [{"question": "A question"}]

    assert service.delete_conversation("thread-1") is True

    agent.checkpointer.delete_thread.assert_called_once_with("thread-1")
    chats.delete_turns.assert_called_once_with("thread-1")


def test_failure_deleting_agent_memory_keeps_the_history(chat):
    service, agent = chat
    chats.get_turns.return_value = [{"question": "A question"}]
    agent.checkpointer.delete_thread.side_effect = RuntimeError("database down")

    with pytest.raises(RuntimeError):
        service.delete_conversation("thread-1")

    chats.delete_turns.assert_not_called()


def test_delete_of_unknown_chat_touches_nothing(chat):
    service, agent = chat
    chats.get_turns.return_value = []

    assert service.delete_conversation("nope") is False
    agent.checkpointer.delete_thread.assert_not_called()


def _tool_chunk(name=None, args=""):
    return SimpleNamespace(tool_call_chunks=[{"name": name, "args": args}])


def _stream(*chunks, node="model"):
    return [(chunk, {"langgraph_node": node}) for chunk in chunks]


def _state():
    source = {"id": "c1", "source": "a.pdf", "content": "It is 30 days."}
    tool = ToolMessage(
        content="",
        tool_call_id="1",
        name="search_knowledge_base",
        artifact={"sources": [source]},
    )
    response = AgentBlock(
        status="answered",
        answer="It is 30 days [[cite:S1]].",
        evidence=[Evidence(source_ref="S1", quote="It is 30 days.")],
    )
    return SimpleNamespace(
        values={
            "messages": [tool],
            "structured_response": response,
            "ref_to_id": {"S1": "kb:c1"},
        }
    )


def test_stream_sends_status_then_tokens_then_checked_answer(chat):
    service, agent = chat
    agent.stream.return_value = _stream(
        _tool_chunk("search_knowledge_base", '{"query": "x"}'),
        _tool_chunk("AgentBlock", '{"status": "answered", "answer": "It is'),
        _tool_chunk(args=" 30 days [[cite"),
        _tool_chunk(args=':S1]].", "evidence": []}'),
    )
    agent.get_state.return_value = _state()

    events = list(service.stream_chat("A question", "thread-1"))

    assert [e["type"] for e in events] == ["status", "token", "token", "token", "final"]
    assert "".join(e["text"] for e in events if e["type"] == "token") == "It is 30 days."
    assert events[-1]["answer"] == "It is 30 days [1]."
    chats.add_turn.assert_called_once_with(
        "thread-1", "A question", "It is 30 days [1].", events[-1]["sources"]
    )


def test_stream_tells_the_client_to_drop_its_draft_on_a_retry(chat):
    service, agent = chat
    agent.stream.return_value = _stream(
        _tool_chunk("AgentBlock", '{"status": "answered", "answer": "First'),
        _tool_chunk("AgentBlock", '{"status": "answered", "answer": "Second'),
    )
    agent.get_state.return_value = _state()

    events = list(service.stream_chat("A question", "thread-1"))

    assert [(e["type"], e.get("text")) for e in events[:3]] == [
        ("token", "First"),
        ("reset", None),
        ("token", "Second"),
    ]


def test_stream_ignores_the_table_tool_model_and_other_tool_arguments(chat):
    service, agent = chat
    agent.stream.return_value = [
        *_stream(_tool_chunk("AgentBlock", '{"answer": "Not the agent'), node="tools"),
        *_stream(_tool_chunk("search_knowledge_base", '{"answer": "Not an answer"}')),
    ]
    agent.get_state.return_value = _state()

    events = list(service.stream_chat("A question", "thread-1"))

    assert [e["type"] for e in events] == ["status", "final"]


def test_stream_with_bad_quotes_raises_and_saves_nothing(chat):
    service, agent = chat
    state = _state()
    state.values["structured_response"].evidence[0].quote = "Invented quote here"
    agent.stream.return_value = []
    agent.get_state.return_value = state

    with pytest.raises(AnswerValidationError):
        list(service.stream_chat("A question", "thread-1"))
    chats.add_turn.assert_not_called()

