"""Check what delete_document removes, and in which order, with Qdrant and Postgres mocked."""

from unittest.mock import Mock

import pytest

from ai_learning_project.db import documents
from ai_learning_project.services import documents as service


@pytest.fixture
def calls(monkeypatch):
    parent = Mock()  # one parent mock, so call order across Qdrant and Postgres is visible
    monkeypatch.setattr(service, "get_qdrant_client", Mock(return_value=parent.client))
    monkeypatch.setattr(documents, "get", Mock(return_value={
        "id": "doc_1", "name": "report", "file_name": "report.pdf"}))
    monkeypatch.setattr(documents, "delete", parent.row_delete)
    return parent


def test_removes_qdrant_points_then_the_row(calls):
    assert service.delete_document("doc_1") is True

    assert [c[0] for c in calls.mock_calls] == ["client.delete", "client.delete", "row_delete"]
    chunk_call, summary_call, _ = calls.mock_calls
    chunk_filter = chunk_call.kwargs["points_selector"].must[0]
    assert chunk_call.args[0] == "rag-chunks"
    assert (chunk_filter.key, chunk_filter.match.value) == ("meta.origin.filename", "report.pdf")
    summary_filter = summary_call.kwargs["points_selector"].must[0]
    assert summary_call.args[0] == "rag-summaries"
    assert (summary_filter.key, summary_filter.match.value) == ("document_name", "report")


def test_files_on_disk_are_left_alone(calls, monkeypatch):
    rmtree = Mock()
    monkeypatch.setattr("shutil.rmtree", rmtree)

    service.delete_document("doc_1")

    rmtree.assert_not_called()


def test_failure_in_qdrant_keeps_the_row_so_delete_can_be_retried(calls):
    calls.client.delete.side_effect = RuntimeError("qdrant down")

    with pytest.raises(RuntimeError):
        service.delete_document("doc_1")

    calls.row_delete.assert_not_called()


def test_unknown_id_touches_nothing(calls, monkeypatch):
    monkeypatch.setattr(documents, "get", Mock(return_value=None))

    assert service.delete_document("nope") is False
    assert calls.mock_calls == []
