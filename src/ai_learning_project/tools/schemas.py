from typing import Literal

from pydantic import BaseModel

from ai_learning_project.schemas import Source


class KnowledgeBaseArtifact(BaseModel):
    source_type: Literal["knowledge_base"] = "knowledge_base"
    sources: list[Source]


class TableArtifact(BaseModel):
    source_type: Literal["table"] = "table"
    tables: list[str]
    sql_queries: list[str]
    tool_results: list[str]
    sources: list[Source]
