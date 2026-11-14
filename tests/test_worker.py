"""Check the worker loop without Redis, Postgres, Qdrant or models."""

import importlib
import sys
from types import ModuleType
from unittest.mock import Mock

import pytest

from ai_learning_project.celery_app import app
from ai_learning_project.db import documents


@pytest.fixture
def worker(monkeypatch):
    # The real modules load the embedding models at import.
    service = ModuleType("ai_learning_project.services.ingestion")
    service.ingest_document = Mock()
    retriever = ModuleType("ai_learning_project.retrieval.retriever")
    retriever.warm_up = Mock()
    monkeypatch.setitem(sys.modules, service.__name__, service)
    monkeypatch.setitem(sys.modules, retriever.__name__, retriever)
    monkeypatch.delitem(sys.modules, "ai_learning_project.worker", raising=False)
    monkeypatch.delitem(app.tasks, "ingest", raising=False)  # else Celery reuses the first import
    monkeypatch.setattr(documents, "get", Mock(return_value={"original_path": "/x/a.pdf"}))
    monkeypatch.setattr(documents, "set_status", Mock())
    monkeypatch.setattr(documents, "set_processing_time", Mock())

    module = importlib.import_module("ai_learning_project.worker")

    module.service = service
    return module


def statuses():
    return [call.args[1:] for call in documents.set_status.call_args_list]


def test_successful_job_goes_processing_then_done(worker):
    worker.handle("d1")

    assert statuses() == [("processing",), ("done", None)]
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


def test_processing_time_is_saved_before_the_final_status(worker, monkeypatch):
    calls = Mock()
    calls.attach_mock(documents.set_status, "status")
    monkeypatch.setattr(documents, "set_processing_time", calls.time)

    worker.handle("d1")

    assert [c[0] for c in calls.mock_calls] == ["status", "time", "status"]
    assert calls.time.call_args.args[0] == "d1"
    assert isinstance(calls.time.call_args.args[1], float)
