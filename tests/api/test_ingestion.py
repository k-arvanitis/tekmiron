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

from ai_learning_project.api.auth import AuthenticatedUser, require_user
from ai_learning_project.db import audit, documents
from ai_learning_project.ingestion import pipeline


@pytest.fixture
def upload(monkeypatch, tmp_path):
    service = ModuleType("ai_learning_project.services.ingestion")
    service.enqueue = Mock()
    monkeypatch.setitem(sys.modules, service.__name__, service)

    # Load only this router: importing the application also initializes the agent.
    path = (
        Path(__file__).resolve().parents[2]
        / "src/ai_learning_project/api/routes/ingestion.py"
    )
    spec = importlib.util.spec_from_file_location("ingestion_router_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(pipeline, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(module, "PROCESSED_DIR", tmp_path / "processed")
    (tmp_path / "uploads").mkdir()
    monkeypatch.setattr(module, "delete_document", Mock())
    for function in ("insert", "set_status"):
        monkeypatch.setattr(documents, function, Mock())
    monkeypatch.setattr(documents, "get_by_name", Mock(return_value=None))
    monkeypatch.setattr(audit, "record", Mock())

    app = FastAPI()
    app.include_router(module.router)
    app.dependency_overrides[require_user] = lambda: AuthenticatedUser(
        user_id="root", groups=[], roles=["rag-admin"], username="karvanitis"
    )
    with TestClient(app, raise_server_exceptions=False) as client:
        yield SimpleNamespace(
            client=client,
            module=module,
            app=app,
            enqueue=service.enqueue,
            delete=module.delete_document,
            uploads=tmp_path / "uploads",
            processed=tmp_path / "processed",
        )


def post(upload, name="report.pdf", content=b"%PDF-1.4", data=None):
    return upload.client.post("/v1/documents", files={"file": (name, content)}, data=data)


def test_upload_keeps_file_name_without_directories(upload):
    response = post(upload, "../../evil.pdf")

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued"
    upload.enqueue.assert_called_once_with(body["document_id"])
    saved_path = upload.uploads / body["document_id"] / "evil.pdf"
    documents.insert.assert_called_once_with(
        body["document_id"], "evil", "evil.pdf", "document", str(saved_path), None
    )


def test_upload_stores_the_chosen_groups(upload):
    response = post(upload, "a.pdf", data={"groups": "/HR"})

    assert response.status_code == 202
    assert documents.insert.call_args.args[5] == ["/HR"]


def test_unknown_group_is_a_422_and_stores_nothing(upload):
    response = post(upload, "a.pdf", data={"groups": "/Everyone"})

    assert response.status_code == 422
    documents.insert.assert_not_called()


def test_upload_is_recorded_in_the_audit_log(upload):
    body = post(upload, "a.pdf", data={"groups": "/HR"}).json()

    audit.record.assert_called_once_with(
        "root", "karvanitis", "upload", body["document_id"], "a", ["/HR"]
    )


def test_a_rejected_upload_is_not_recorded(upload):
    post(upload, "a.exe")

    audit.record.assert_not_called()


def test_upload_marks_the_row_queued_before_it_is_pushed(upload):
    order = []
    documents.set_status.side_effect = lambda *a: order.append("status")
    upload.enqueue.side_effect = lambda *a: order.append("push")

    doc_id = post(upload).json()["document_id"]

    assert order == ["status", "push"]
    documents.set_status.assert_called_once_with(doc_id, "queued")


def test_spreadsheet_upload_is_typed_spreadsheet(upload):
    post(upload, "sales.xlsx", b"x")

    assert documents.insert.call_args.args[3] == "spreadsheet"


def test_unsupported_extension_is_a_415_and_stores_nothing(upload):
    response = post(upload, "notes.txt")

    assert response.status_code == 415
    documents.insert.assert_not_called()


def test_oversized_file_is_a_413_and_stores_nothing(upload, monkeypatch):
    monkeypatch.setattr(upload.module, "MAX_UPLOAD_BYTES", 4)

    response = post(upload, content=b"12345")

    assert response.status_code == 413
    documents.insert.assert_not_called()
    assert list(upload.uploads.iterdir()) == []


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
    upload.enqueue.assert_not_called()
    upload.delete.assert_not_called()


def test_reupload_of_a_failed_document_cleans_up_and_retries(upload):
    documents.get_by_name.return_value = {"id": "doc_old", "status": "failed"}

    response = post(upload)

    assert response.status_code == 202
    upload.delete.assert_called_once_with("doc_old")


def test_failed_document_with_a_leftover_folder_can_be_uploaded_again(upload):
    documents.get_by_name.return_value = {"id": "doc_old", "status": "failed"}
    (upload.processed / "report").mkdir(parents=True)

    assert post(upload).status_code == 202


def test_losing_an_upload_race_is_a_409_and_leaves_no_folder(upload):
    documents.insert.side_effect = psycopg.errors.UniqueViolation()

    response = post(upload)

    assert response.status_code == 409
    upload.enqueue.assert_not_called()
    assert list(upload.uploads.iterdir()) == []


def test_queue_down_marks_the_row_failed_and_is_a_503(upload):
    upload.enqueue.side_effect = ConnectionError("redis down")

    response = post(upload)

    assert response.status_code == 503
    doc_id = documents.insert.call_args.args[0]
    assert documents.set_status.call_args_list[-1].args == (doc_id, "failed", "redis down")


def test_already_processed_name_is_a_409_and_stores_nothing(upload):
    (upload.processed / "report").mkdir(parents=True)

    response = post(upload)

    assert response.status_code == 409
    documents.insert.assert_not_called()
    upload.enqueue.assert_not_called()


def test_only_an_admin_can_upload(upload):
    upload.app.dependency_overrides[require_user] = lambda: AuthenticatedUser(
        user_id="bob", groups=["/Employees"], roles=[]
    )

    assert post(upload).status_code == 403
    assert list(upload.uploads.iterdir()) == []
