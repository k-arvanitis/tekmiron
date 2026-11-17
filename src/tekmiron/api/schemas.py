from uuid import UUID

from pydantic import BaseModel, Field

from tekmiron.config import MAX_MESSAGE_CHARS, MAX_THREAD_ID_CHARS
from tekmiron.schemas import SourceLocation


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    thread_id: str = Field(min_length=1, max_length=MAX_THREAD_ID_CHARS)

class CitedPassage(BaseModel):
    source_ref: str
    chunk_id: str | int | UUID
    content: str | None = None
    # The exact words the agent quoted from this passage (checked against `content`).
    quotes: list[str] = Field(default_factory=list)
    table: dict | None = None  # spreadsheet sources: the rows a lookup read
    result: dict | None = None  # spreadsheet sources: what the query returned
    locations: list[SourceLocation] = Field(default_factory=list)


class CitedSource(BaseModel):
    citation_id: int
    document_id: str | None = None
    source: str | None = None
    headings: list[str] | None = None
    locations: list[SourceLocation] = Field(default_factory=list)
    passages: list[CitedPassage] = Field(default_factory=list)


class ChatMetrics(BaseModel):
    latency_s: float
    first_token_s: float | None = None  # None on /chat and on abstentions that stream no answer text
    cost_usd: float | None = None  # None if the provider reports no cost


class ChatResponse(BaseModel):
    answer: str
    sources: list[CitedSource]
    metrics: ChatMetrics
    # Each search this turn and all its hits, cited or not (see rounds_this_turn).
    rounds: list[dict] = Field(default_factory=list)
