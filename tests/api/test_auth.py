"""Check the API key and rate limit without Redis."""

from unittest.mock import Mock

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from ai_learning_project.api import auth


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(auth, "API_KEYS", {"key-a": "alice"})
    monkeypatch.setattr(auth, "RATE_LIMIT_PER_MINUTE", 2)
    monkeypatch.setattr(auth, "redis", Mock())
    auth.redis.pipeline.return_value.execute.return_value = [1, True]
    app = FastAPI()

    @app.get("/who", dependencies=[Depends(auth.require_api_key)])
    def who():
        return {}

    return TestClient(app)


def test_missing_or_wrong_key_is_a_401_and_touches_no_counter(client):
    assert client.get("/who").status_code == 401
    assert client.get("/who", headers={"Authorization": "Bearer nope"}).status_code == 401
    auth.redis.pipeline.assert_not_called()


def test_valid_key_passes_and_counts_under_its_name(client):
    response = client.get("/who", headers={"Authorization": "Bearer key-a"})

    assert response.status_code == 200
    window = auth.redis.pipeline.return_value.incr.call_args.args[0]
    assert window.startswith("rate:alice:")


def test_over_the_limit_is_a_429(client):
    auth.redis.pipeline.return_value.execute.return_value = [3, True]

    assert client.get("/who", headers={"Authorization": "Bearer key-a"}).status_code == 429


def test_no_keys_configured_refuses_everything(client, monkeypatch):
    monkeypatch.setattr(auth, "API_KEYS", {})

    assert client.get("/who", headers={"Authorization": "Bearer "}).status_code == 401


def test_docs_page_gets_an_authorize_button(client):
    schemes = client.app.openapi()["components"]["securitySchemes"]

    assert schemes["HTTPBearer"]["scheme"] == "bearer"
