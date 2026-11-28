"""Qdrant connection and collection management."""

import logging

from qdrant_client import QdrantClient, models
from qdrant_client.models import Distance

from tekmiron.config import (
    QDRANT_CHUNKS_COLLECTION,
    QDRANT_DENSE_VECTOR_SIZE,
    QDRANT_HOST,
    QDRANT_PORT,
    QDRANT_SUMMARIES_COLLECTION,
)

logger = logging.getLogger(__name__)


def get_qdrant_client() -> QdrantClient:
    """Create and return a client connected to the local Qdrant instance."""
    client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)

    try:
        ensure_collections(client)
    except Exception:
        logger.exception(
            "Could not connect to Qdrant at %s:%s", QDRANT_HOST, QDRANT_PORT
        )
        raise

    return client


def ensure_collections(client: QdrantClient):
    """Create any missing collection, so an empty Qdrant (fresh install) works."""
    existing = {c.name for c in client.get_collections().collections}
    for name in (QDRANT_CHUNKS_COLLECTION, QDRANT_SUMMARIES_COLLECTION):
        if name in existing:
            continue
        try:
            create_collection(client, name)
            logger.info("Created collection %s", name)
        except Exception:
            # api and worker start together; the other one may have just created it
            if not client.collection_exists(name):
                raise


def create_collection(
    client: QdrantClient,
    collection_name: str,
):
    """
    Create the Qdrant chunk collection with two vector representations:
    dense BGE embeddings for semantic search and sparse BM25 vectors
    for lexical search.
    """
    client.create_collection(
        collection_name=collection_name,
        vectors_config={
            "dense": models.VectorParams(
                size=QDRANT_DENSE_VECTOR_SIZE, distance=Distance.COSINE
            )
        },
        sparse_vectors_config={
            "sparse": models.SparseVectorParams(modifier=models.Modifier.IDF)
        },
    )
    create_access_index(client, collection_name)


def create_access_index(client: QdrantClient, collection_name: str):
    """Index the group list that retrieval filters on."""
    client.create_payload_index(
        collection_name,
        field_name="allowed_groups",
        field_schema=models.PayloadSchemaType.KEYWORD,
    )


def reset_collection(client: QdrantClient, collection_name: str):
    """
    Delete the existing summaries collection, if present, and recreate it
    with the current vector configuration.

    Useful when the collection schema or embedding setup changes.
    """
    if client.collection_exists(collection_name):
        client.delete_collection(collection_name=collection_name)

    create_collection(client, collection_name)

    logger.info("Reset collection %s", collection_name)
