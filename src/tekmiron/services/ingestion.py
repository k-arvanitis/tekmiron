"""Ingest an uploaded file using the shared ingestion pipeline."""

from pathlib import Path

from tekmiron.celery_app import app
from tekmiron.ingestion.pipeline import process_file
from tekmiron.retrieval.retriever import _client, _model


def enqueue(doc_id: str) -> None:
    """Send the worker a job to ingest this document."""
    app.send_task("ingest", args=[doc_id])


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
