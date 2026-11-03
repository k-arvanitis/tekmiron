"""Check the upload HTTP contract without running real ingestion."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def upload_client(monkeypatch):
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
    app = FastAPI()
    app.include_router(module.router)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, service.ingest_document


def test_upload_keeps_file_name_without_directories(upload_client):
    client, ingest_document = upload_client
    ingest_document.return_value = Path("/processed/evil")

    response = client.post(
        "/v1/documents", files={"file": ("../../evil.pdf", b"%PDF-1.4")}
    )

    assert response.status_code == 201
    assert response.json() == {"document_id": "evil", "status": "processed"}
    saved_path = ingest_document.call_args.args[0]
    assert saved_path.name == "evil.pdf"
    assert ".." not in saved_path.parts


def test_upload_of_existing_document_is_a_409(upload_client):
    client, ingest_document = upload_client
    ingest_document.side_effect = FileExistsError("Document already exists: report")

    response = client.post(
        "/v1/documents", files={"file": ("report.pdf", b"%PDF-1.4")}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Document already exists."}
