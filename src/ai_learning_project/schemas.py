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


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    source_ref: str = Field(pattern=r"^S[1-9]\d*$")
    quote: str = Field(min_length=1)


class AnswerBlock(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str = Field(min_length=1)
    evidence: list[Evidence] = Field(min_length=1)


class AgentBlock(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    status: Literal["answered", "abstained"]
    blocks: list[AnswerBlock]

    @model_validator(mode="after")
    def validate_status(self) -> Self:
        if self.status == "answered" and not self.blocks:
            raise ValueError("Answered responses require at least one block.")
        if self.status == "abstained" and self.blocks:
            raise ValueError("Abstained responses must have no blocks.")

        return self
