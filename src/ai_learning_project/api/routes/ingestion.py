import logging
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory

from fastapi import APIRouter, HTTPException, UploadFile

from ai_learning_project.ingestion.pipeline import SUPPORTED_EXTENSIONS
from ai_learning_project.services.ingestion import ingest_document

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["ingestion"])


@router.post("/documents", status_code=201)
def upload_document(file: UploadFile) -> dict[str, str]:
    try:
        extension = Path(file.filename or "").suffix.lower()

        if extension not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=415,
                detail="Unsupported file type.",
            )

        with TemporaryDirectory() as temporary_dir:
            path = Path(temporary_dir) / Path(file.filename).name

            with path.open("wb") as destination:
                copyfileobj(file.file, destination)

            if path.stat().st_size == 0:
                raise HTTPException(
                    status_code=400,
                    detail="The uploaded file is empty.",
                )

            try:
                document_dir = ingest_document(path)
            except FileExistsError as error:
                raise HTTPException(
                    status_code=409, detail="Document already exists.") from error
            except Exception as error:
                logger.exception("Document ingestion failed")
                raise HTTPException(
                    status_code=500,
                    detail="Document ingestion failed.",
                ) from error

        return {
            "document_id": document_dir.name,
            "status": "processed",
        }
    finally:
        file.file.close()
