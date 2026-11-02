"""Check run_chat error mapping without initializing the real agent."""

import importlib
import sys
from types import ModuleType
from unittest.mock import Mock

import pytest

from ai_learning_project.errors import AnswerGenerationError


@pytest.fixture
def chat(monkeypatch):
    fake = ModuleType("ai_learning_project.agent")
    fake.agent = Mock()
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    monkeypatch.delitem(sys.modules, "ai_learning_project.services.chat", raising=False)
    return importlib.import_module("ai_learning_project.services.chat"), fake.agent


def test_missing_structured_response_raises(chat):
    service, agent = chat
    agent.invoke.return_value = {"messages": []}

    with pytest.raises(AnswerGenerationError):
        service.run_chat("A question", "thread-1")
