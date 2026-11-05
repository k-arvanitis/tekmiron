import logging
import shutil
from pathlib import Path
from uuid import uuid4

import psycopg
from fastapi import APIRouter, HTTPException, UploadFile

from ai_learning_project.config import UPLOADS_DIR
from ai_learning_project.db import documents
from ai_learning_project.ingestion.pipeline import (
    SPREADSHEET_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
)
from ai_learning_project.services.documents import delete_document
from ai_learning_project.services.ingestion import ingest_document

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["ingestion"])

DUPLICATE = "Document already exists."


@router.post("/documents", status_code=201)
def upload_document(file: UploadFile) -> dict[str, str]:
    try:
        file_name = Path(file.filename or "").name
        extension = Path(file_name).suffix.lower()

        if extension not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=415,
                detail="Unsupported file type.",
            )

        name = Path(file_name).stem
        existing = documents.get_by_name(name)
        if existing and existing["status"] != "failed":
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
            documents.insert(doc_id, name, file_name, doc_type, str(path))
        except psycopg.errors.UniqueViolation as error:
            # Two uploads of the same name raced: the other one won.
            shutil.rmtree(upload_dir)
            raise HTTPException(status_code=409, detail=DUPLICATE) from error

        documents.set_status(doc_id, "processing")
        try:
            ingest_document(path)
        except FileExistsError as error:
            documents.set_status(doc_id, "failed", str(error))
            raise HTTPException(status_code=409, detail=DUPLICATE) from error
        except Exception as error:
            logger.exception("Document ingestion failed")
            documents.set_status(doc_id, "failed", str(error))
            raise HTTPException(
                status_code=500,
                detail="Document ingestion failed.",
            ) from error

        documents.set_status(doc_id, "done")
        return {"document_id": doc_id, "status": "done"}
    finally:
        file.file.close()
