"""Check run_chat error mapping without initializing the real agent."""

import importlib
import sys
from types import ModuleType
from unittest.mock import Mock

import pytest

from ai_learning_project.db import chats
from ai_learning_project.errors import AnswerGenerationError
from ai_learning_project.schemas import AgentBlock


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
        "structured_response": AgentBlock(status="abstained", blocks=[]),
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
