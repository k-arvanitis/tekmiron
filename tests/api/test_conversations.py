"""Check the conversation routes without Postgres or the real agent."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_learning_project.api.auth import AuthenticatedUser, require_user
from ai_learning_project.db import chats


@pytest.fixture
def client(monkeypatch):
    service = ModuleType("ai_learning_project.services.chat")
    service.delete_conversation = Mock(return_value=True)
    monkeypatch.setitem(sys.modules, service.__name__, service)
    for function in ("list_conversations", "get_turns"):
        monkeypatch.setattr(chats, function, Mock())

    # Load only this router: importing the application also initializes the agent.
    path = (
        Path(__file__).resolve().parents[2]
        / "src/ai_learning_project/api/routes/conversations.py"
    )
    spec = importlib.util.spec_from_file_location("conversations_router_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    app = FastAPI()
    app.include_router(module.router)
    app.dependency_overrides[require_user] = lambda: AuthenticatedUser(
        user_id="bob", groups=[], roles=[]
    )
    return TestClient(app), service.delete_conversation


def test_list_returns_the_chats(client):
    http, _ = client
    chats.list_conversations.return_value = [{"thread_id": "t1", "title": "A question"}]

    assert http.get("/v1/conversations").json() == [{"thread_id": "t1", "title": "A question"}]
    chats.list_conversations.assert_called_once_with("bob")


def test_messages_return_saved_answers_and_sources(client):
    http, _ = client
    turn = {"question": "Q", "answer": "A", "sources": [{"citation_id": 1}]}
    chats.get_turns.return_value = [turn]

    assert http.get("/v1/conversations/t1/messages").json() == [turn]
    chats.get_turns.assert_called_once_with("bob", "t1")


def test_messages_of_unknown_chat_are_a_404(client):
    http, _ = client
    chats.get_turns.return_value = []

    assert http.get("/v1/conversations/nope/messages").status_code == 404


def test_delete_returns_204_and_404(client):
    http, delete_conversation = client

    assert http.delete("/v1/conversations/t1").status_code == 204
    delete_conversation.assert_called_once_with("bob", "t1")

    delete_conversation.return_value = False
    assert http.delete("/v1/conversations/t1").status_code == 404
