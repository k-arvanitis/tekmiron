from uuid import UUID

from pydantic import BaseModel, Field

from ai_learning_project.config import MAX_MESSAGE_CHARS, MAX_THREAD_ID_CHARS
from ai_learning_project.schemas import SourceLocation


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    thread_id: str = Field(min_length=1, max_length=MAX_THREAD_ID_CHARS)

class CitedPassage(BaseModel):
    source_ref: str
    chunk_id: str | int | UUID
    content: str | None = None
    locations: list[SourceLocation] = Field(default_factory=list)


class CitedSource(BaseModel):
    citation_id: int
    document_id: str | None = None
    source: str | None = None
    headings: list[str] | None = None
    locations: list[SourceLocation] = Field(default_factory=list)
    passages: list[CitedPassage] = Field(default_factory=list)


class ChatResponse(BaseModel):
    answer: str
    sources: list[CitedSource]
