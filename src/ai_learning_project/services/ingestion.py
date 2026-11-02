"""Ingest an uploaded file using the shared ingestion pipeline."""

from pathlib import Path

from ai_learning_project.ingestion.pipeline import process_file
from ai_learning_project.retrieval.embeddings import load_embedding_model
from ai_learning_project.retrieval.vector_store import get_qdrant_client


def ingest_document(path: Path) -> Path:
    """Process one saved upload and submit its artifacts for indexing."""
    return process_file(
        path=path,
        model=load_embedding_model(),
        client=get_qdrant_client(),
    )
