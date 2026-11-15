from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ai_learning_project.api.auth import (
    ADMIN_ROLE,
    AuthenticatedUser,
    require_admin,
    require_user,
)
from ai_learning_project.config import (
    DEFAULT_ACCESS,
    DOCUMENT_ACCESS,
    UPLOADS_DIR,
)
from ai_learning_project.db import audit, documents
from ai_learning_project.services.documents import delete_document, parsed_pages, sheets

router = APIRouter(prefix="/v1", tags=["documents"])

User = Annotated[AuthenticatedUser, Depends(require_user)]


def _public(row: dict, user: AuthenticatedUser) -> dict:
    """Hide the server path (and the access groups, from non-admins); say if the original is downloadable."""
    hidden = {"original_path"} | (set() if ADMIN_ROLE in user.roles else {"allowed_groups"})
    return {k: v for k, v in row.items() if k not in hidden} | {
        "has_file": row["original_path"] is not None
    }


def _can_read(row: dict, user: AuthenticatedUser) -> bool:
    groups = row["allowed_groups"] or DOCUMENT_ACCESS.get(row["name"], DEFAULT_ACCESS)
    return bool(set(groups) & set(user.groups))


def _get_or_404(document_id: str, user: AuthenticatedUser) -> dict:
    row = documents.get(document_id)
    # Same 404 for a missing and a forbidden document: don't reveal it exists.
    if row is None or not _can_read(row, user):
        raise HTTPException(status_code=404, detail="Document not found.")
    return row


@router.get("/documents")
def list_documents(user: User) -> list[dict]:
    return [_public(row, user) for row in documents.list_all() if _can_read(row, user)]


@router.get("/documents/{document_id}")
def get_document(document_id: str, user: User) -> dict:
    return _public(_get_or_404(document_id, user), user)


@router.get("/documents/{document_id}/file")
def get_document_file(document_id: str, user: User) -> FileResponse:
    row = _get_or_404(document_id, user)
    path = Path(row["original_path"]) if row["original_path"] else None
    # The path comes from the database row, never from the URL.
    if path is None or not path.is_relative_to(UPLOADS_DIR) or not path.is_file():
        raise HTTPException(status_code=404, detail="Original file not available.")
    return FileResponse(path, filename=row["file_name"])


@router.get("/documents/{document_id}/parsed")
def get_parsed(document_id: str, user: User) -> dict:
    """The text ingestion extracted (OCR for scans), page by page, and the summary."""
    row = _get_or_404(document_id, user)
    if row["doc_type"] != "document" or row["status"] != "done":
        raise HTTPException(status_code=404, detail="Parsed text not available.")
    return parsed_pages(row["name"])


@router.get("/documents/{document_id}/sheets")
def get_sheets(document_id: str, user: User) -> list[dict]:
    """Each sheet's raw rows from the original file next to the cleaned table SQL runs on."""
    row = _get_or_404(document_id, user)
    if row["doc_type"] != "spreadsheet" or row["status"] != "done" or not row["original_path"]:
        raise HTTPException(status_code=404, detail="Sheets not available.")
    return sheets(row["name"], Path(row["original_path"]))


@router.delete("/documents/{document_id}", status_code=204)
def remove_document(
    document_id: str, user: Annotated[AuthenticatedUser, Depends(require_admin)]
) -> None:
    row = _get_or_404(document_id, user)
    if not delete_document(document_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    audit.record(
        user.user_id, user.username, "delete", document_id, row["name"], row["allowed_groups"]
    )
