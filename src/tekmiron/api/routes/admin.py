from typing import Annotated, Literal

from fastapi import APIRouter, Depends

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
