"""One-off: tag existing Qdrant points with allowed_groups and index the field. Safe to re-run."""

from qdrant_client import models

from ai_learning_project.config import (
    DEFAULT_ACCESS,
    DOCUMENT_ACCESS,
    PROCESSED_DIR,
    QDRANT_CHUNKS_COLLECTION,
    QDRANT_SUMMARIES_COLLECTION,
)
from ai_learning_project.retrieval.vector_store import (
    create_access_index,
    get_qdrant_client,
)


def by_key(key: str, value: str) -> models.Filter:
    return models.Filter(must=[models.FieldCondition(key=key, match=models.MatchValue(value=value))])


client = get_qdrant_client()
for collection in (QDRANT_CHUNKS_COLLECTION, QDRANT_SUMMARIES_COLLECTION):
    create_access_index(client, collection)

for doc_dir in sorted(PROCESSED_DIR.iterdir()):
    groups = DOCUMENT_ACCESS.get(doc_dir.name, DEFAULT_ACCESS)
    client.set_payload(QDRANT_SUMMARIES_COLLECTION, {"allowed_groups": groups}, points=by_key("document_name", doc_dir.name))
    # chunks carry the file name with its extension, so match by stem in Python
    for ext in (".pdf", ".pptx", ".docx"):
        client.set_payload(QDRANT_CHUNKS_COLLECTION, {"allowed_groups": groups}, points=by_key("meta.origin.filename", doc_dir.name + ext))
    print(doc_dir.name, groups)
