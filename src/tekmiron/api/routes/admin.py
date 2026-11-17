from functools import lru_cache
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from langsmith import Client

from tekmiron.api.auth import require_admin
from tekmiron.config import ADMIN_DAYS, ADMIN_ROWS, MANY_SEARCHES
from tekmiron.db import turn_log

# Metrics only: no question or answer text. Rounds (search queries) are not returned.
router = APIRouter(prefix="/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/errors")
def errors_per_day() -> list[dict]:
    return turn_log.errors_per_day(ADMIN_DAYS)


@router.get("/failures")
def latest_failures() -> list[dict]:
    return turn_log.latest_failures(ADMIN_ROWS)


@router.get("/slowest")
def slowest(by: Annotated[Literal["latency_s", "cost_usd"], "Sort column"] = "latency_s") -> list[dict]:
    return turn_log.slowest(by, ADMIN_ROWS)


@router.get("/flagged")
def flagged() -> list[dict]:
    return turn_log.flagged(MANY_SEARCHES, ADMIN_ROWS)


@router.get("/overview")
def overview(days: Annotated[int, Query(ge=1, le=90)] = 7) -> dict:
    return turn_log.overview(days)


@lru_cache(maxsize=256)
def _trace_url(trace_id: UUID) -> str:
    return Client().read_run(trace_id).url


@router.get("/trace/{trace_id}")
def trace_url(trace_id: UUID) -> dict:
    """The LangSmith link of one turn. Fails when tracing is off or the trace is not uploaded yet."""
    try:
        return {"url": _trace_url(trace_id)}
    except Exception:  # noqa: BLE001 - the client raises several error types, all mean "no link"
        raise HTTPException(404, "Trace not found in LangSmith (tracing off, or not uploaded yet)") from None
