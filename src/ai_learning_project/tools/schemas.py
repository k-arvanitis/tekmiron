from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from ai_learning_project.schemas import Source


@dataclass
class Access:
    """Who is asking. The API fills it from the verified token; the model never sees it."""

    groups: list[str]


def groups_of(runtime) -> list[str] | None:
    """The caller's groups, or None (no filter) when no Access was passed: eval and CLI only."""
    return runtime.context.groups if runtime and runtime.context else None


class KnowledgeBaseArtifact(BaseModel):
    source_type: Literal["knowledge_base"] = "knowledge_base"
    sources: list[Source]


class TableArtifact(BaseModel):
    source_type: Literal["table"] = "table"
    tables: list[str]
    sql_queries: list[str]
    tool_results: list[str]
    sources: list[Source]
