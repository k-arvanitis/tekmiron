"""Check the worker loop without Redis, Postgres, Qdrant or models."""

import importlib
import sys
from types import ModuleType
from unittest.mock import Mock

import pytest

from ai_learning_project.db import documents


@pytest.fixture
def worker(monkeypatch):
    # The real modules load the embedding model and open a Redis client at import.
    service = ModuleType("ai_learning_project.services.ingestion")
    service.ingest_document = Mock()
    service.redis = Mock()
    retriever = ModuleType("ai_learning_project.retrieval.retriever")
    retriever.warm_up = Mock()
    monkeypatch.setitem(sys.modules, service.__name__, service)
    monkeypatch.setitem(sys.modules, retriever.__name__, retriever)
    monkeypatch.delitem(sys.modules, "ai_learning_project.worker", raising=False)
    monkeypatch.setattr(documents, "get", Mock(return_value={"original_path": "/x/a.pdf"}))
    monkeypatch.setattr(documents, "set_status", Mock())

    module = importlib.import_module("ai_learning_project.worker")

    module.service = service
    return module


def statuses():
    return [call.args[1:] for call in documents.set_status.call_args_list]


def test_successful_job_goes_processing_then_done(worker):
    worker.handle("d1")

    assert statuses() == [("processing",), ("done",)]
    assert str(worker.service.ingest_document.call_args.args[0]) == "/x/a.pdf"


def test_failed_job_is_marked_failed_with_the_error(worker):
    worker.service.ingest_document.side_effect = RuntimeError("ocr down")

    worker.handle("d1")

    assert statuses() == [("processing",), ("failed", "ocr down")]


def test_job_for_a_deleted_document_is_skipped(worker):
    documents.get.return_value = None

    worker.handle("d1")

    worker.service.ingest_document.assert_not_called()
    documents.set_status.assert_not_called()


def test_unfinished_jobs_go_back_to_the_queue_on_start(worker):
    worker.redis.lmove.side_effect = ["d1", "d2", None]

    worker.requeue_unfinished()

    assert worker.redis.lmove.call_count == 3
    worker.redis.lmove.assert_called_with(
        "ingest:processing", "ingest:queue", "LEFT", "RIGHT"
    )
