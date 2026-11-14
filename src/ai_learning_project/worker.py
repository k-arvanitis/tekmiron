"""Ingestion worker: a Celery task that indexes one document.

Run with: make worker
"""

import logging
import time
from pathlib import Path

from celery.signals import worker_ready

from ai_learning_project.celery_app import app
from ai_learning_project.db import documents
from ai_learning_project.retrieval.retriever import warm_up
from ai_learning_project.services.ingestion import ingest_document

logger = logging.getLogger(__name__)


@worker_ready.connect
def load_models(**_) -> None:
    warm_up()


@app.task(name="ingest")
def handle(doc_id: str) -> None:
    doc = documents.get(doc_id)
    if doc is None:  # deleted while it waited
        return
    documents.set_status(doc_id, "processing")
    start = time.perf_counter()
    try:
        ingest_document(Path(doc["original_path"]))
        status, error = "done", None
    except Exception as exc:
        logger.exception("Ingestion failed for %s", doc_id)
        status, error = "failed", str(exc)
    documents.finish(doc_id, status, error, round(time.perf_counter() - start, 1))
