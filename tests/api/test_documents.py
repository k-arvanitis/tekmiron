"""Check the document routes without Postgres or Qdrant."""

from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tekmiron.api.auth import AuthenticatedUser, require_user
from tekmiron.api.routes import documents as routes
from tekmiron.db import audit, documents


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


def test_admins_see_the_groups_that_apply_for_older_documents(client):
    # Documents ingested before upload-time groups have none stored: the config decides.
    documents.list_all.return_value = [row(name="Salary_Bands_2026"), row(name="report")]
    client.app.dependency_overrides[require_user] = lambda: AuthenticatedUser(
        user_id="root", groups=["/Employees", "/HR"], roles=["rag-admin"]
    )

    body = client.get("/v1/documents").json()

    assert [d["allowed_groups"] for d in body] == [["/HR"], ["/Employees", "/HR"]]


def test_admins_see_every_document_even_outside_their_groups(client):
    # Admins manage documents; chat search still filters them by their own groups.
    documents.list_all.return_value = [row(name="Salary_Bands_2026")]
    documents.get.return_value = row(name="Salary_Bands_2026")
    as_admin(client)  # /Employees only

    assert [d["name"] for d in client.get("/v1/documents").json()] == ["Salary_Bands_2026"]
    assert client.get("/v1/documents/doc_1").status_code == 200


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


def test_preview_serves_the_pdf_copy_and_404s_without_one(client, tmp_path):
    original = tmp_path / "doc_1" / "deck.pptx"
    original.parent.mkdir()
    original.write_bytes(b"pptx")
    documents.get.return_value = row(file_name="deck.pptx", original_path=str(original))

    assert client.get("/v1/documents/doc_1/file?preview=true").status_code == 404

    (original.parent / "deck.preview.pdf").write_bytes(b"%PDF-1.4")
    response = client.get("/v1/documents/doc_1/file?preview=true")

    assert response.status_code == 200
    assert response.content == b"%PDF-1.4"
    assert client.get("/v1/documents/doc_1/file").content == b"pptx"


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


def test_parsed_text_is_returned_page_by_page(client, monkeypatch, tmp_path):
    from docling_core.types.doc import (
        BoundingBox,
        DocItemLabel,
        DoclingDocument,
        ProvenanceItem,
        Size,
    )

    from tekmiron.services import documents as service

    document = DoclingDocument(name="report")
    for page_no, text in ((1, "First page text."), (2, "Second page text.")):
        document.add_page(page_no=page_no, size=Size(width=600, height=800))
        prov = ProvenanceItem(page_no=page_no, bbox=BoundingBox(l=0, t=20, r=100, b=0), charspan=(0, len(text)))
        document.add_text(label=DocItemLabel.TEXT, text=text, prov=prov)
    folder = tmp_path / "report"
    folder.mkdir()
    document.save_as_json(folder / "document.json")
    (folder / "document_summary.json").write_text('{"content": "A short report."}')
    monkeypatch.setattr(service, "PROCESSED_DIR", tmp_path)

    body = client.get("/v1/documents/doc_1/parsed").json()

    assert body["summary"] == "A short report."
    assert [(p["page_no"], p["markdown"]) for p in body["pages"]] == [
        (1, "First page text."),
        (2, "Second page text."),
    ]


def test_sheets_show_raw_rows_next_to_the_cleaned_table(client, monkeypatch, tmp_path):
    from tekmiron.services import documents as service

    original = tmp_path / "doc_1" / "sales.csv"
    original.parent.mkdir()
    original.write_text("Sales report,\nRegion,Revenue\nNorth,10\nSouth,\n")
    folder = tmp_path / "processed" / "sales" / "sales"
    folder.mkdir(parents=True)
    (folder / "cleaned.csv").write_text("Region,Revenue\nNorth,10\nSouth,\n")
    (folder / "metadata.json").write_text('{"header_rows": [1], "data_start_row": 2}')
    monkeypatch.setattr(service, "PROCESSED_DIR", tmp_path / "processed")
    documents.get.return_value = row(
        name="sales", file_name="sales.csv", doc_type="spreadsheet", original_path=str(original)
    )

    [sheet] = client.get("/v1/documents/doc_1/sheets").json()

    assert sheet["sheet"] == "sales"
    assert sheet["metadata"]["data_start_row"] == 2
    assert sheet["raw_rows"][0] == ["Sales report", None]
    assert sheet["cleaned_columns"] == ["Region", "Revenue"]
    assert sheet["cleaned_rows"] == [["North", 10.0], ["South", None]]
    assert sheet["total_rows"] == 2

    [later] = client.get("/v1/documents/doc_1/sheets?start=1").json()
    assert later["cleaned_rows"] == [["South", None]]
    assert later["raw_rows"] == sheet["raw_rows"]
    assert client.get("/v1/documents/doc_1/sheets?start=-1").status_code == 422


def test_parsed_and_sheets_are_404_for_the_wrong_type_or_unfinished(client):
    assert client.get("/v1/documents/doc_1/sheets").status_code == 404
    documents.get.return_value = row(status="processing")
    assert client.get("/v1/documents/doc_1/parsed").status_code == 404
