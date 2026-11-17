"""Show what ingestion made of a document, and remove a document from every place it is stored."""

import json
import shutil
from pathlib import Path

import pandas as pd
from docling_core.types.doc import DoclingDocument
from qdrant_client import models

from tekmiron.config import (
    PROCESSED_DIR,
    QDRANT_CHUNKS_COLLECTION,
    QDRANT_SUMMARIES_COLLECTION,
    SHEET_PREVIEW_ROWS,
    UPLOADS_DIR,
)
from tekmiron.db import documents
from tekmiron.ingestion.excel import read_sheets
from tekmiron.ingestion.ocr import to_markdown
from tekmiron.retrieval.vector_store import get_qdrant_client


def parsed_pages(name: str) -> dict:
    """The parsed text of a PDF, DOCX or PPTX page by page, and its summary."""
    folder = PROCESSED_DIR / name
    document = DoclingDocument.load_from_json(folder / "document.json")
    summary = json.loads((folder / "document_summary.json").read_text())["content"]
    # A DOCX has no pages: its whole text is then one page.
    page_numbers = sorted(document.pages) or [None]
    return {
        "summary": summary,
        "pages": [{"page_no": p, "markdown": to_markdown(document, p)} for p in page_numbers],
    }


def _rows(frame: pd.DataFrame, start: int = 0) -> list[list]:
    # to_json turns NaN into null and dates into text, which plain json.dumps cannot.
    window = frame.iloc[start : start + SHEET_PREVIEW_ROWS]
    return json.loads(window.to_json(orient="values", date_format="iso"))


def sheets(name: str, original: Path, start: int = 0) -> list[dict]:
    """Each sheet as it is in the file (first rows) and as cleaned for SQL (rows from `start`)."""
    result = []
    for sheet, raw in read_sheets(original).items():
        folder = PROCESSED_DIR / name / sheet
        cleaned = pd.read_csv(folder / "cleaned.csv")
        result.append({
            "sheet": sheet,
            # header_rows, data_start_row, notes, table_description
            "metadata": json.loads((folder / "metadata.json").read_text()),
            "raw_rows": _rows(raw),
            "cleaned_columns": list(cleaned.columns),
            "cleaned_rows": _rows(cleaned, start),
            "total_rows": len(cleaned),
        })
    return result


def _match(key: str, value: str) -> models.Filter:
    return models.Filter(
        must=[models.FieldCondition(key=key, match=models.MatchValue(value=value))]
    )


def delete_document(doc_id: str) -> bool:
    """Delete a document's Qdrant points, files and registry row; False if the ID is unknown.

    The row goes last: if a step fails, the row is still there to retry from,
    and every step is safe to repeat.
    """
    doc = documents.get(doc_id)
    if doc is None:
        return False

    client = get_qdrant_client()
    # Chunks carry the file name (docling's origin); summaries carry the file stem.
    client.delete(
        QDRANT_CHUNKS_COLLECTION,
        points_selector=_match("meta.origin.filename", doc["file_name"]),
    )
    client.delete(
        QDRANT_SUMMARIES_COLLECTION,
        points_selector=_match("document_name", doc["name"]),
    )
    # Without these, re-uploading the same name is refused as a duplicate.
    shutil.rmtree(PROCESSED_DIR / doc["name"], ignore_errors=True)
    shutil.rmtree(UPLOADS_DIR / doc["id"], ignore_errors=True)
    documents.delete(doc_id)
    return True
