"""Check the admin metrics routes without Postgres."""

from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tekmiron.api.auth import AuthenticatedUser, require_user
from tekmiron.api.routes import admin
from tekmiron.api.routes.admin import router
from tekmiron.config import ADMIN_DAYS, ADMIN_ROWS, MANY_SEARCHES
from tekmiron.db import turn_log

PATHS = ["/v1/admin/errors", "/v1/admin/failures", "/v1/admin/slowest", "/v1/admin/flagged", "/v1/admin/overview"]


@pytest.fixture
def make_client(monkeypatch):
    for function in ("errors_per_day", "latest_failures", "slowest", "flagged"):
        monkeypatch.setattr(turn_log, function, Mock(return_value=[{"id": 1}]))
    monkeypatch.setattr(turn_log, "overview", Mock(return_value={"days": [], "total": {}}))

    def make(roles):
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[require_user] = lambda: AuthenticatedUser(
            user_id="u", groups=[], roles=roles
        )
        return TestClient(app)

    return make


@pytest.mark.parametrize("path", PATHS)
def test_only_admins_can_read_the_metrics(make_client, path):
    assert make_client([]).get(path).status_code == 403
    assert make_client(["rag-admin"]).get(path).status_code == 200


def test_routes_pass_the_configured_window_and_row_count(make_client):
    http = make_client(["rag-admin"])

    http.get("/v1/admin/errors")
    http.get("/v1/admin/failures")
    http.get("/v1/admin/flagged")

    turn_log.errors_per_day.assert_called_once_with(ADMIN_DAYS)
    turn_log.latest_failures.assert_called_once_with(ADMIN_ROWS)
    turn_log.flagged.assert_called_once_with(MANY_SEARCHES, ADMIN_ROWS)


def test_slowest_sorts_by_latency_by_default_and_rejects_other_columns(make_client):
    http = make_client(["rag-admin"])

    http.get("/v1/admin/slowest")
    http.get("/v1/admin/slowest?by=cost_usd")
    rejected = http.get("/v1/admin/slowest?by=user_id; DROP TABLE turn_log")

    assert [c.args for c in turn_log.slowest.call_args_list] == [
        ("latency_s", ADMIN_ROWS), ("cost_usd", ADMIN_ROWS)
    ]
    assert rejected.status_code == 422


def test_overview_defaults_to_a_week_and_bounds_the_window(make_client):
    http = make_client(["rag-admin"])

    http.get("/v1/admin/overview")
    http.get("/v1/admin/overview?days=30")

    assert [c.args for c in turn_log.overview.call_args_list] == [(7,), (30,)]
    assert http.get("/v1/admin/overview?days=0").status_code == 422
    assert http.get("/v1/admin/overview?days=91").status_code == 422


TRACE = "/v1/admin/trace/01a1eabf-16c1-7611-92d3-57c419fa6ba8"


def test_trace_link_is_for_admins_and_missing_traces_give_404(make_client, monkeypatch):
    monkeypatch.setattr(admin, "_trace_url", Mock(return_value="https://smith.example/r/1"))

    assert make_client([]).get(TRACE).status_code == 403
    ok = make_client(["rag-admin"]).get(TRACE)
    assert ok.json() == {"url": "https://smith.example/r/1"}

    admin._trace_url.side_effect = RuntimeError("not found")
    assert make_client(["rag-admin"]).get(TRACE).status_code == 404
    assert make_client(["rag-admin"]).get("/v1/admin/trace/not-a-uuid").status_code == 422
