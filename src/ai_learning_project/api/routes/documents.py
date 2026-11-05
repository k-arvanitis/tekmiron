from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ai_learning_project.config import UPLOADS_DIR
from ai_learning_project.db import documents
from ai_learning_project.services.documents import delete_document

router = APIRouter(prefix="/v1", tags=["documents"])


def _public(row: dict) -> dict:
    """Hide the server path; tell the client whether the original is downloadable."""
    return {k: v for k, v in row.items() if k != "original_path"} | {
        "has_file": row["original_path"] is not None
    }


def _get_or_404(document_id: str) -> dict:
    row = documents.get(document_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return row


@router.get("/documents")
def list_documents() -> list[dict]:
    return [_public(row) for row in documents.list_all()]


@router.get("/documents/{document_id}")
def get_document(document_id: str) -> dict:
    return _public(_get_or_404(document_id))


@router.get("/documents/{document_id}/file")
def get_document_file(document_id: str) -> FileResponse:
    row = _get_or_404(document_id)
    path = Path(row["original_path"]) if row["original_path"] else None
    # The path comes from the database row, never from the URL.
    if path is None or not path.is_relative_to(UPLOADS_DIR) or not path.is_file():
        raise HTTPException(status_code=404, detail="Original file not available.")
    return FileResponse(path, filename=row["file_name"])


@router.delete("/documents/{document_id}", status_code=204)
def remove_document(document_id: str) -> None:
    if not delete_document(document_id):
        raise HTTPException(status_code=404, detail="Document not found.")
