import logging
import shutil
from pathlib import Path
from typing import Annotated
from uuid import uuid4

import psycopg
from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile

from ai_learning_project.api.auth import AuthenticatedUser, require_admin
from ai_learning_project.config import (
    ACCESS_GROUPS,
    MAX_UPLOAD_BYTES,
    PROCESSED_DIR,
    UPLOADS_DIR,
)
from ai_learning_project.db import audit, documents
from ai_learning_project.ingestion.pipeline import (
    SPREADSHEET_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
)
from ai_learning_project.services.documents import delete_document
from ai_learning_project.services.ingestion import enqueue

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["ingestion"])

DUPLICATE = "Document already exists."


@router.post("/documents", status_code=202, dependencies=[Depends(require_admin)])
def upload_document(
    file: UploadFile,
    user: Annotated[AuthenticatedUser, Depends(require_admin)],
    groups: Annotated[str, Form()] = "",
) -> dict[str, str]:
    allowed = [g.strip() for g in groups.split(",") if g.strip()]
    if not set(allowed) <= set(ACCESS_GROUPS):
        raise HTTPException(
            status_code=422, detail=f"Groups must be from: {', '.join(ACCESS_GROUPS)}."
        )
    try:
        file_name = Path(file.filename or "").name
        extension = Path(file_name).suffix.lower()

        if extension not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=415,
                detail="Unsupported file type.",
            )

        if file.size and file.size > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="File too large.")

        name = Path(file_name).stem
        existing = documents.get_by_name(name)
        if existing and existing["status"] != "failed":
            raise HTTPException(status_code=409, detail=DUPLICATE)
        # The worker overwrites processed files so a crashed job can be re-run,
        # so a name that is already processed must be refused here (a failed one is re-run).
        if not existing and (PROCESSED_DIR / name).exists():
            raise HTTPException(status_code=409, detail=DUPLICATE)
        if existing:
            # A failed upload may have left Qdrant points behind: clear them and its row.
            delete_document(existing["id"])

        doc_id = str(uuid4())
        upload_dir = UPLOADS_DIR / doc_id
        upload_dir.mkdir(parents=True)
        path = upload_dir / file_name

        with path.open("wb") as destination:
            shutil.copyfileobj(file.file, destination)

        if path.stat().st_size == 0:
            shutil.rmtree(upload_dir)
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is empty.",
            )

        doc_type = "spreadsheet" if extension in SPREADSHEET_EXTENSIONS else "document"
        try:
            documents.insert(doc_id, name, file_name, doc_type, str(path), allowed or None)
        except psycopg.errors.UniqueViolation as error:
            # Two uploads of the same name raced: the other one won.
            shutil.rmtree(upload_dir)
            raise HTTPException(status_code=409, detail=DUPLICATE) from error

        documents.set_status(doc_id, "queued")  # before the push: the worker sets "processing"
        try:
            enqueue(doc_id)
        except Exception as error:
            logger.exception("Could not queue the document")
            documents.set_status(doc_id, "failed", str(error))
            raise HTTPException(status_code=503, detail="Queue unavailable.") from error

        audit.record(user.user_id, user.username, "upload", doc_id, name, allowed or None)
        return {"document_id": doc_id, "status": "queued"}
    finally:
        file.file.close()
