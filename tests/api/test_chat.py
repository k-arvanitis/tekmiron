"""Check the chat HTTP contract without initializing the real agent."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_learning_project.errors import AnswerGenerationError, AnswerValidationError


@pytest.fixture
def chat_client(monkeypatch):
    service = ModuleType("ai_learning_project.services.chat")
    service.run_chat = Mock()
    service.stream_chat = Mock()
    monkeypatch.setitem(sys.modules, service.__name__, service)
    from ai_learning_project.api.auth import AuthenticatedUser, require_user

    # Load only this router: importing the application also initializes ingestion.
    path = (
        Path(__file__).resolve().parents[2]
        / "src/ai_learning_project/api/routes/chat.py"
    )
    spec = importlib.util.spec_from_file_location("chat_router_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    app = FastAPI()
    app.include_router(module.router)
    app.dependency_overrides[require_user] = lambda: AuthenticatedUser(
        user_id="u1", groups=["/Employees"], roles=[]
    )
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, service.run_chat


def test_chat_returns_cited_answer_and_passages(chat_client):
    client, run_chat = chat_client
    source = {
        "citation_id": 1,
        "source": "policy.pdf",
        "headings": ["Travel"],
        "locations": [{"page_no": 3}],
        "passages": [
            {
                "source_ref": "S1",
                "chunk_id": "chunk-1",
                "content": "Claims are due within 30 days.",
                "locations": [{"page_no": 3}],
            }
        ],
    }
    run_chat.return_value = {
        "answer": "Submit claims within 30 days. [1]",
        "sources": [source],
        "retrieved_sources": [{"id": "internal-only"}],
        "metrics": {"latency_s": 1.5, "first_token_s": 0.4, "cost_usd": 0.002},
        "rounds": [],
    }

    response = client.post(
        "/v1/chat", json={"message": "When are claims due?", "thread_id": "chat-1"}
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"answer", "sources", "metrics", "rounds"}
    assert body["metrics"] == run_chat.return_value["metrics"]
    assert body["answer"] == run_chat.return_value["answer"]
    assert len(body["sources"]) == 1
    assert body["sources"][0]["source"] == "policy.pdf"
    assert body["sources"][0]["citation_id"] == 1
    assert (
        body["sources"][0]["passages"][0]["content"] == source["passages"][0]["content"]
    )
    assert body["sources"][0]["passages"][0]["locations"][0]["page_no"] == 3
    run_chat.assert_called_once_with(
        message="When are claims due?",
        user_id="u1",
        thread_id="chat-1",
        groups=["/Employees"],
    )


def test_chat_returns_abstention_without_sources(chat_client):
    from ai_learning_project.prompts import REFUSAL_SENTENCE

    client, run_chat = chat_client
    run_chat.return_value = {
        "answer": REFUSAL_SENTENCE,
        "sources": [],
        "metrics": {"latency_s": 2.0},
        "rounds": [],
    }

    response = client.post(
        "/v1/chat", json={"message": "An unknown fact?", "thread_id": "chat-1"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": REFUSAL_SENTENCE,
        "sources": [],
        "metrics": {"latency_s": 2.0, "first_token_s": None, "cost_usd": None},
        "rounds": [],
    }


@pytest.mark.parametrize(
    ("error", "detail"),
    [
        (
            AnswerGenerationError("no reply"),
            "Could not generate an answer. Please try again.",
        ),
        (
            AnswerValidationError("Quote does not match source: S99"),
            "Could not generate a validated answer. Please try again.",
        ),
    ],
)
def test_chat_answer_errors_return_safe_502(chat_client, error, detail):
    client, run_chat = chat_client
    run_chat.side_effect = error

    response = client.post(
        "/v1/chat", json={"message": "A question", "thread_id": "chat-1"}
    )

    assert response.status_code == 502
    assert response.json() == {"detail": detail}


def test_chat_unexpected_value_error_is_a_500(chat_client):
    client, run_chat = chat_client
    run_chat.side_effect = ValueError("bug in our code")

    response = client.post(
        "/v1/chat", json={"message": "A question", "thread_id": "chat-1"}
    )

    assert response.status_code == 500


@pytest.mark.parametrize(
    "payload",
    [
        {"message": "", "thread_id": "chat-1"},
        {"message": "A question", "thread_id": ""},
        {"message": "A question"},
        {"message": "x" * 2001, "thread_id": "chat-1"},
        {"message": "A question", "thread_id": "t" * 101},
    ],
)
def test_chat_rejects_invalid_requests_before_calling_service(chat_client, payload):
    client, run_chat = chat_client

    response = client.post("/v1/chat", json=payload)

    assert response.status_code == 422
    run_chat.assert_not_called()


def _events(response):
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line
    ]


def _stream_chat_client(chat_client, events):
    client, _ = chat_client
    service = sys.modules["ai_learning_project.services.chat"]
    service.stream_chat.side_effect = events
    return client


REQUEST = {"message": "When are claims due?", "thread_id": "chat-1"}


def test_stream_sends_events_and_hides_internal_fields(chat_client):
    def events(*_):
        yield {"type": "status", "text": "Searching documents..."}
        yield {"type": "token", "text": "Soon"}
        yield {"type": "final", "answer": "Soon [1]", "sources": [], "metrics": {"latency_s": 1.5, "first_token_s": 0.4, "cost_usd": 0.002}, "rounds": [], "retrieved_sources": ["internal"]}

    client = _stream_chat_client(chat_client, events)

    response = client.post("/v1/chat/stream", json=REQUEST)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert _events(response) == [
        {"type": "status", "text": "Searching documents..."},
        {"type": "token", "text": "Soon"},
        {"type": "final", "answer": "Soon [1]", "sources": [], "metrics": {"latency_s": 1.5, "first_token_s": 0.4, "cost_usd": 0.002}, "rounds": []},
    ]


@pytest.mark.parametrize(
    ("error", "detail"),
    [
        (AnswerValidationError("internal"), "Could not generate a validated answer. Please try again."),
        (AnswerGenerationError("internal"), "Could not generate an answer. Please try again."),
        (RuntimeError("provider down"), "Could not generate an answer. Please try again."),
    ],
)
def test_stream_failure_after_the_draft_is_an_error_event(chat_client, error, detail):
    def events(*_):
        yield {"type": "token", "text": "Draft"}
        raise error

    client = _stream_chat_client(chat_client, events)

    response = client.post("/v1/chat/stream", json=REQUEST)

    assert _events(response) == [
        {"type": "token", "text": "Draft"},
        {"type": "error", "detail": detail},
    ]
