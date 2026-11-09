"""Ingestion worker: takes document IDs off the Redis queue and indexes them.

Run with: uv run --env-file .env python -m ai_learning_project.worker
"""

import logging
from pathlib import Path

from ai_learning_project.config import INGEST_PROCESSING, INGEST_QUEUE
from ai_learning_project.db import documents
from ai_learning_project.retrieval.retriever import warm_up
from ai_learning_project.services.ingestion import ingest_document, redis

logger = logging.getLogger(__name__)


def handle(doc_id: str) -> None:
    doc = documents.get(doc_id)
    if doc is None:  # deleted while it waited
        return
    documents.set_status(doc_id, "processing")
    try:
        ingest_document(Path(doc["original_path"]))
    except Exception as error:
        logger.exception("Ingestion failed for %s", doc_id)
        documents.set_status(doc_id, "failed", str(error))
    else:
        documents.set_status(doc_id, "done")


def requeue_unfinished() -> None:
    """Jobs still in `processing` belong to a worker that died: run them again."""
    while redis.lmove(INGEST_PROCESSING, INGEST_QUEUE, "LEFT", "RIGHT"):
        pass


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    warm_up()
    requeue_unfinished()
    while True:
        # Wait for a job; it moves to `processing` so a crash does not lose it.
        # 1 s, not forever: redis-py drops a connection that is silent for 5 s.
        doc_id = redis.blmove(INGEST_QUEUE, INGEST_PROCESSING, 1, "RIGHT", "LEFT")
        if doc_id is None:
            continue
        handle(doc_id)
        redis.lrem(INGEST_PROCESSING, 1, doc_id)


if __name__ == "__main__":
    main()
