"""Ingest an uploaded file using the shared ingestion pipeline."""

from pathlib import Path

from redis import Redis

from ai_learning_project.config import INGEST_QUEUE, REDIS_URL
from ai_learning_project.ingestion.pipeline import process_file
from ai_learning_project.retrieval.retriever import _client, _model

redis = Redis.from_url(REDIS_URL, decode_responses=True)


def enqueue(doc_id: str) -> None:
    """Add a document ID to the queue the worker reads from."""
    redis.lpush(INGEST_QUEUE, doc_id)


def ingest_document(path: Path) -> Path:
    """Process one saved upload and submit its artifacts for indexing.

    override=True so a job re-run after a worker crash can reuse its folder;
    point IDs are derived from the file name, so indexing again overwrites.
    """
    return process_file(
        path=path,
        model=_model,
        client=_client,
        override=True,
    )
