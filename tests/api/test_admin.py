"""Check the admin metrics routes without Postgres."""

from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tekmiron.api.auth import AuthenticatedUser, require_user
from tekmiron.api.routes.admin import router
from tekmiron.config import ADMIN_DAYS, ADMIN_ROWS, MANY_SEARCHES
from tekmiron.db import turn_log

PATHS = ["/v1/admin/errors", "/v1/admin/failures", "/v1/admin/slowest", "/v1/admin/flagged"]


@pytest.fixture
def make_client(monkeypatch):
    for function in ("errors_per_day", "latest_failures", "slowest", "flagged"):
        monkeypatch.setattr(turn_log, function, Mock(return_value=[{"id": 1}]))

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
