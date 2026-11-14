"""Remove a document from every place it is stored."""

import shutil

from qdrant_client import models

from ai_learning_project.config import (
    PROCESSED_DIR,
    QDRANT_CHUNKS_COLLECTION,
    QDRANT_SUMMARIES_COLLECTION,
    UPLOADS_DIR,
)
from ai_learning_project.db import documents
from ai_learning_project.retrieval.vector_store import get_qdrant_client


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
