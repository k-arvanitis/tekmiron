"""Check that only the UI origin may call the API from a browser."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_learning_project.api.cors import add_cors
from ai_learning_project.config import UI_ORIGIN


def _preflight(origin):
    app = FastAPI()
    add_cors(app)
    return TestClient(app).options(
        "/v1/chat",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization",
        },
    )


def test_ui_origin_is_allowed():
    response = _preflight(UI_ORIGIN)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == UI_ORIGIN


def test_other_origin_is_refused():
    response = _preflight("http://evil.example")

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
