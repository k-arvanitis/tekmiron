"""Check the upload HTTP contract without Postgres, Qdrant or real ingestion."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_learning_project.db import documents


@pytest.fixture
def upload(monkeypatch, tmp_path):
    service = ModuleType("ai_learning_project.services.ingestion")
    service.ingest_document = Mock()
    monkeypatch.setitem(sys.modules, service.__name__, service)

    # Load only this router: importing the application also initializes the agent.
    path = (
        Path(__file__).resolve().parents[2]
        / "src/ai_learning_project/api/routes/ingestion.py"
    )
    spec = importlib.util.spec_from_file_location("ingestion_router_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "UPLOADS_DIR", tmp_path)
    monkeypatch.setattr(module, "delete_document", Mock())
    for function in ("insert", "set_status"):
        monkeypatch.setattr(documents, function, Mock())
    monkeypatch.setattr(documents, "get_by_name", Mock(return_value=None))

    app = FastAPI()
    app.include_router(module.router)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield SimpleNamespace(
            client=client,
            ingest=service.ingest_document,
            delete=module.delete_document,
            uploads=tmp_path,
        )


def post(upload, name="report.pdf", content=b"%PDF-1.4"):
    return upload.client.post("/v1/documents", files={"file": (name, content)})


def test_upload_keeps_file_name_without_directories(upload):
    response = post(upload, "../../evil.pdf")

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "done"
    saved_path = upload.ingest.call_args.args[0]
    assert saved_path.name == "evil.pdf"
    assert saved_path.parent == upload.uploads / body["document_id"]
    documents.insert.assert_called_once_with(
        body["document_id"], "evil", "evil.pdf", "document", str(saved_path)
    )


def test_upload_walks_the_status_to_done(upload):
    response = post(upload)

    doc_id = response.json()["document_id"]
    statuses = [call.args[1] for call in documents.set_status.call_args_list]
    assert statuses == ["processing", "done"]
    assert {call.args[0] for call in documents.set_status.call_args_list} == {doc_id}


def test_spreadsheet_upload_is_typed_spreadsheet(upload):
    post(upload, "sales.xlsx", b"x")

    assert documents.insert.call_args.args[3] == "spreadsheet"


def test_unsupported_extension_is_a_415_and_stores_nothing(upload):
    response = post(upload, "notes.txt")

    assert response.status_code == 415
    documents.insert.assert_not_called()


def test_empty_file_is_a_400_and_leaves_no_folder(upload):
    response = post(upload, content=b"")

    assert response.status_code == 400
    documents.insert.assert_not_called()
    assert list(upload.uploads.iterdir()) == []


def test_upload_of_existing_document_is_a_409(upload):
    documents.get_by_name.return_value = {"id": "doc_1", "status": "done"}

    response = post(upload)

    assert response.status_code == 409
    assert response.json() == {"detail": "Document already exists."}
    upload.ingest.assert_not_called()
    upload.delete.assert_not_called()


def test_reupload_of_a_failed_document_cleans_up_and_retries(upload):
    documents.get_by_name.return_value = {"id": "doc_old", "status": "failed"}

    response = post(upload)

    assert response.status_code == 201
    upload.delete.assert_called_once_with("doc_old")


def test_losing_an_upload_race_is_a_409_and_leaves_no_folder(upload):
    documents.insert.side_effect = psycopg.errors.UniqueViolation()

    response = post(upload)

    assert response.status_code == 409
    upload.ingest.assert_not_called()
    assert list(upload.uploads.iterdir()) == []


def test_failed_ingestion_marks_the_row_failed(upload):
    upload.ingest.side_effect = RuntimeError("model down")

    response = post(upload)

    assert response.status_code == 500
    doc_id = documents.insert.call_args.args[0]
    assert documents.set_status.call_args_list[-1].args == (doc_id, "failed", "model down")


def test_processed_folder_collision_is_a_409_and_marks_the_row_failed(upload):
    upload.ingest.side_effect = FileExistsError("Document already exists: report")

    response = post(upload)

    assert response.status_code == 409
    assert documents.set_status.call_args_list[-1].args[1] == "failed"
