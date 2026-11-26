"""Ingestion worker: a Celery task that indexes one document.

Run with: make worker
"""

import logging
import time

from celery.signals import worker_ready

from tekmiron.celery_app import app
from tekmiron.config import UPLOADS_DIR
from tekmiron.db import documents
from tekmiron.preview import make_preview
from tekmiron.retrieval.retriever import warm_up
from tekmiron.services.ingestion import ingest_document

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
        original = documents.locate(doc["original_path"], UPLOADS_DIR)
        ingest_document(original)
        make_preview(original)
        status, error = "done", None
    except Exception as exc:
        logger.exception("Ingestion failed for %s", doc_id)
        status, error = "failed", str(exc)
    documents.finish(doc_id, status, error, round(time.perf_counter() - start, 1))
