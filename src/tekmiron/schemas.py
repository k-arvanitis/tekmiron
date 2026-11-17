"""Define shared application data structures."""

from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SourceLocation(BaseModel):
    self_ref: str | None = None
    label: str | None = None
    page_no: int | None = None
    bbox: dict[str, Any] | None = None
    charspan: list[int] | None = None


class Source(BaseModel):
    citation_id: int | None = None
    retrieval_rank: int
    id: str | int | UUID
    score: float | None = None
    content: str | None = None
    source: str | None = None
    issued: str | None = None
    headings: list[str] | None = None
    locations: list[SourceLocation] = Field(default_factory=list)
    # Table sources: the rows a lookup read, {columns, rows: [{row, cells}]}
    table: dict | None = None
    # Table sources: what the query returned, {columns, rows: [[cell, ...]]}
    result: dict | None = None


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    source_ref: str = Field(pattern=r"^S[1-9]\d*$")
    quote: str = Field(min_length=1)


class AgentBlock(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    status: Literal["answered", "abstained", "declined"]
    # Flat on purpose: the provider streams a top-level string token by token, but
    # sends a nested list in one piece (measured on qwen3.6-flash, 2026-11-06).
    # The answer comes before the evidence so that it streams first.
    answer: str
    evidence: list[Evidence]

    @model_validator(mode="after")
    def validate_status(self) -> Self:
        if self.status == "answered" and not (self.answer.strip() and self.evidence):
            raise ValueError("Answered responses require an answer and evidence.")
        if self.status != "answered" and (self.answer or self.evidence):
            raise ValueError("Abstained and declined responses must have no answer or evidence.")

        return self
