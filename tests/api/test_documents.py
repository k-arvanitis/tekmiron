"""Check the document routes without Postgres or Qdrant."""

from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_learning_project.api.auth import AuthenticatedUser, require_user
from ai_learning_project.api.routes import documents as routes
from ai_learning_project.db import audit, documents


def row(**overrides):
    return {
        "id": "doc_1",
        "name": "report",
        "file_name": "report.pdf",
        "doc_type": "document",
        "status": "done",
        "error": None,
        "issued": "2026-01-01",
        "original_path": None,
        "allowed_groups": None,
        "created_at": "2026-11-05T10:00:00+00:00",
    } | overrides


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(routes, "UPLOADS_DIR", tmp_path)
    monkeypatch.setattr(routes, "delete_document", Mock(return_value=True))
    monkeypatch.setattr(documents, "get", Mock(return_value=row()))
    monkeypatch.setattr(audit, "record", Mock())
    monkeypatch.setattr(documents, "list_all", Mock(return_value=[row()]))
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[require_user] = lambda: AuthenticatedUser(
        user_id="bob", groups=["/Employees"], roles=[]
    )
    return TestClient(app)


def as_admin(client):
    client.app.dependency_overrides[require_user] = lambda: AuthenticatedUser(
        user_id="root", groups=["/Employees"], roles=["rag-admin"]
    )


def test_list_hides_the_server_path_and_flags_the_file(client):
    documents.list_all.return_value = [row(original_path="/srv/data/uploads/x/a.pdf")]

    body = client.get("/v1/documents").json()

    assert "original_path" not in body[0]
    assert body[0]["has_file"] is True


def test_only_admins_see_the_access_groups(client):
    documents.list_all.return_value = [row(allowed_groups=["/Employees"])]

    assert "allowed_groups" not in client.get("/v1/documents").json()[0]
    assert "allowed_groups" not in client.get("/v1/documents/doc_1").json()
    as_admin(client)
    assert client.get("/v1/documents").json()[0]["allowed_groups"] == ["/Employees"]


def test_get_unknown_document_is_a_404(client):
    documents.get.return_value = None

    assert client.get("/v1/documents/nope").status_code == 404


def test_file_is_served_under_its_original_name(client, tmp_path):
    original = tmp_path / "doc_1" / "report.pdf"
    original.parent.mkdir()
    original.write_bytes(b"%PDF-1.4")
    documents.get.return_value = row(original_path=str(original))

    response = client.get("/v1/documents/doc_1/file")

    assert response.status_code == 200
    assert response.content == b"%PDF-1.4"
    assert "report.pdf" in response.headers["content-disposition"]


def test_file_is_a_404_when_no_original_was_kept(client):
    assert client.get("/v1/documents/doc_1/file").status_code == 404


def test_file_outside_the_uploads_folder_is_never_served(client, tmp_path):
    secret = tmp_path.parent / "secret.txt"
    secret.write_text("secret")
    documents.get.return_value = row(original_path=str(secret))

    assert client.get("/v1/documents/doc_1/file").status_code == 404


def test_delete_returns_204_and_404(client):
    as_admin(client)
    assert client.delete("/v1/documents/doc_1").status_code == 204

    audit.record.assert_called_once()
    assert audit.record.call_args.args[2:5] == ("delete", "doc_1", "report")

    audit.record.reset_mock()
    routes.delete_document.return_value = False
    assert client.delete("/v1/documents/doc_1").status_code == 404
    audit.record.assert_not_called()


def test_hr_only_document_is_hidden_from_employees(client):
    documents.list_all.return_value = [row(), row(id="doc_2", name="Salary_Bands_2026")]
    documents.get.return_value = row(id="doc_2", name="Salary_Bands_2026")

    assert [d["id"] for d in client.get("/v1/documents").json()] == ["doc_1"]
    assert client.get("/v1/documents/doc_2").status_code == 404
    assert client.get("/v1/documents/doc_2/file").status_code == 404
    assert client.delete("/v1/documents/doc_2").status_code == 403
    routes.delete_document.assert_not_called()


def test_only_an_admin_can_delete(client):
    assert client.delete("/v1/documents/doc_1").status_code == 403
    routes.delete_document.assert_not_called()

    as_admin(client)
    assert client.delete("/v1/documents/doc_1").status_code == 204


def test_groups_chosen_at_upload_decide_who_can_read(client):
    documents.get.return_value = row(allowed_groups=["/HR"])  # Bob is /Employees only

    assert client.get("/v1/documents/doc_1").status_code == 404

    documents.get.return_value = row(allowed_groups=["/Employees"])

    assert client.get("/v1/documents/doc_1").status_code == 200
