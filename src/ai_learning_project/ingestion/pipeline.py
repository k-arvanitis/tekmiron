"""Coordinate folder-level document extraction and summary generation."""

import argparse
import logging
import shutil
import time
from pathlib import Path
from uuid import uuid4

from ai_learning_project.config import PROCESSED_DIR, UPLOADS_DIR
from ai_learning_project.db import documents
from ai_learning_project.ingestion.enrichment import (
    enrich_document_chunks,
    generate_document_summary,
)
from ai_learning_project.ingestion.excel import ingest_excel
from ai_learning_project.ingestion.indexer import (
    index_document_summary,
    index_excel_summary,
    index_processed_document,
)
from ai_learning_project.ingestion.ocr import ingest_pdf
from ai_learning_project.retrieval.embeddings import load_embedding_model
from ai_learning_project.retrieval.vector_store import get_qdrant_client

logger = logging.getLogger(__name__)


SPREADSHEET_EXTENSIONS = {".xlsx", ".xls", ".csv"}
DOCUMENT_EXTENSIONS = {".docx", ".doc", ".pdf", ".ppt", ".pptx"}
SUPPORTED_EXTENSIONS = SPREADSHEET_EXTENSIONS | DOCUMENT_EXTENSIONS


def process_file(
    path: str | Path,
    model,
    client,
    output_dir: str | Path = PROCESSED_DIR,
    override: bool = False,
) -> Path:
    """Process and index one file; propagate failures to the caller."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")
    extension = path.suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {extension}")

    output_dir = Path(output_dir)
    document_dir = output_dir / path.stem
    if document_dir.exists() and not override:
        raise FileExistsError(f"Document already exists: {path.stem}")

    if extension in SPREADSHEET_EXTENSIONS:
        document_dir = ingest_excel(excel_path=path, output_dir=output_dir)
        index_excel_summary(document_dir=document_dir, client=client, model=model)
    else:
        document_dir = ingest_pdf(path, output_dir=output_dir)
        generate_document_summary(document_dir)
        enrich_document_chunks(document_dir)
        index_document_summary(document_dir=document_dir, client=client, model=model)
        index_processed_document(document_dir=document_dir, client=client, model=model)

    return document_dir


def new_upload_path(file_name: str) -> tuple[str, Path]:
    """A new document id and its original's path, data/uploads/<id>/<file_name> (folder created).

    Shared by the API upload and folder ingestion, so both keep originals the same way.
    """
    doc_id = str(uuid4())
    path = UPLOADS_DIR / doc_id / file_name
    path.parent.mkdir(parents=True)
    return doc_id, path


def register(doc_id: str, path: Path, allowed_groups: list[str] | None = None) -> None:
    """Add the documents row for a saved original."""
    doc_type = "spreadsheet" if path.suffix.lower() in SPREADSHEET_EXTENSIONS else "document"
    documents.insert(doc_id, path.stem, path.name, doc_type, str(path), allowed_groups)


def keep_original(path: Path, seconds: float) -> None:
    """Folder ingestion: keep the file and register it as done, like an API upload that finished."""
    if documents.get_by_name(path.stem):
        return
    doc_id, kept = new_upload_path(path.name)
    shutil.copy2(path, kept)
    register(doc_id, kept)
    documents.finish(doc_id, "done", None, seconds)


def process_folder(
    model,
    client,
    input_dir: str = "data/raw",
    output_dir: str | Path = PROCESSED_DIR,
    override: bool = False,
):
    """Process supported files, logging failures and continuing with the folder."""
    processed_document_count = 0
    for path in Path(input_dir).iterdir():
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        try:
            start = time.perf_counter()
            process_file(path, model, client, output_dir, override)
            keep_original(path, round(time.perf_counter() - start, 1))
        except FileExistsError:
            logger.info("Skipping already processed: %s", path.name)
        except Exception:
            logger.exception("Failed to process %s", path.name)
        else:
            processed_document_count += 1

    logger.info("Successfully processed %d files", processed_document_count)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Ingest PDFs of a folder, extract thier content, generate chunks and metadata, and create document summary."
    )

    parser.add_argument("input", type=str, help="Path to the input PDFs folder.")

    parser.add_argument(
        "--output",
        type=str,
        required=False,
        help="Path to the output PDFs folder. data/processed by default.",
        default=str(PROCESSED_DIR),
    )

    parser.add_argument(
        "--override",
        action="store_true",
        help="Override already processed documents.",
    )

    args = parser.parse_args()

    model = load_embedding_model()
    client = get_qdrant_client()

    process_folder(
        model,
        client,
        args.input,
        output_dir=args.output,
        override=args.override,
    )


if __name__ == "__main__":
    main()
