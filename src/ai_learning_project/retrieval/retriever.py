"""Retrieve relevant chunks using fused dense and sparse Qdrant searches."""

import argparse
import logging
import threading

from qdrant_client import models

from ai_learning_project.config import (
    QDRANT_CHUNKS_COLLECTION,
    QDRANT_SUMMARIES_COLLECTION,
    RERANK_LIMIT,
    RETRIEVAL_LIMIT,
    RETRIEVAL_PREFETCH_LIMIT,
)
from ai_learning_project.retrieval.embeddings import (
    embed_texts,
    load_embedding_model,
)
from ai_learning_project.retrieval.rerank import load_reranker, rerank
from ai_learning_project.retrieval.vector_store import (
    get_qdrant_client,
)

logger = logging.getLogger(__name__)

_model = load_embedding_model()
_client = get_qdrant_client()

_reranker_model = load_reranker()

# The models and the Qdrant client above are shared by every search, but they
# are not safe to use from two threads at once. The agent's ToolNode runs
# parallel tool calls on a thread pool, so two searches can overlap. The worst
# offender is qdrant-client's local BM25 inference for models.Document: it
# queues and hands out vectors through shared, unlocked dicts, so overlapping
# searches raise "dictionary changed size during iteration", send Qdrant the
# wrong vector type (400 "Conversion between sparse and regular vectors
# failed"), or silently search with the other query's BM25 vector.
# This lock makes searches take turns. It costs a fraction of a second when two
# searches overlap, which is negligible next to the LLM calls.
# ponytail: one global lock serializes all searches; if search throughput ever
# matters, give each worker its own client/models or move embedding to a service.
_search_lock = threading.Lock()


def _filter(doc_type: str | None, groups: list[str] | None) -> models.Filter | None:
    """Keep only points of this type that one of the caller's groups may read."""
    must = []
    if doc_type:
        must.append(models.FieldCondition(key="type", match=models.MatchValue(value=doc_type)))
    if groups is not None:
        must.append(models.FieldCondition(key="allowed_groups", match=models.MatchAny(any=groups)))
    return models.Filter(must=must) if must else None


def search_summaries(
    query: str,
    limit: int = 10,
    doc_type: str | None = None,
    groups: list[str] | None = None,
):
    """
    Retrieve most relevant document summaries from the summaries Qdrant collection.

    groups=None applies no access filter (CLI and eval); the API always passes the user's groups.
    """
    # Take turns with other searches; see the comment on _search_lock.
    with _search_lock:
        dense_embedding = embed_texts(_model, [query])[0]

        prefetch_limit = max(RETRIEVAL_PREFETCH_LIMIT, limit * 2)
        query_filter = _filter(doc_type, groups)

        try:
            response = _client.query_points(
                collection_name=QDRANT_SUMMARIES_COLLECTION,
                prefetch=[
                    models.Prefetch(
                        query=models.Document(text=query, model="Qdrant/bm25"),
                        using="sparse",
                        limit=prefetch_limit,
                        filter=query_filter,
                    ),
                    models.Prefetch(
                        query=dense_embedding.tolist(),
                        using="dense",
                        limit=prefetch_limit,
                        filter=query_filter,
                    ),
                ],
                # Fuse
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=limit,
                with_payload=True,
            )
        except Exception:
            logger.exception("Vector Search failed for query: %s", query)
            raise

        retrieved_points = response.points

        return retrieved_points


def retrieve(query: str, limit: int = RERANK_LIMIT, groups: list[str] | None = None):
    """
    Retrieve the most relevant chunks for a query.

    Runs dense (semantic) and sparse (BM25) search in parallel via Qdrant's
    prefetch, then fuses the two rankings with Reciprocal Rank Fusion (RRF).

    Args:
        query: The user's search text.
        limit: Number of reranked results to return.
        groups: Caller's groups; only chunks allowed for one of them are searched.
            None applies no access filter (CLI and eval); the API always passes the user's groups.

    Returns:
        The top ``limit`` reranked points, with payload attached.
    """

    # Take turns with other searches; see the comment on _search_lock.
    with _search_lock:
        dense_embedding = embed_texts(_model, [query])[0]

        prefetch_limit = max(RETRIEVAL_PREFETCH_LIMIT, limit * 2)
        access_filter = _filter(None, groups)

        try:
            response = _client.query_points(
                collection_name=QDRANT_CHUNKS_COLLECTION,
                prefetch=[
                    models.Prefetch(
                        query=models.Document(text=query, model="Qdrant/bm25"),
                        using="sparse",
                        limit=prefetch_limit,
                        filter=access_filter,
                    ),
                    models.Prefetch(
                        query=dense_embedding.tolist(),
                        using="dense",
                        limit=prefetch_limit,
                        filter=access_filter,
                    ),
                ],
                # Fuse
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=max(RETRIEVAL_LIMIT, limit),
                with_payload=True,
            )
        except Exception:
            logger.exception("Vector Search failed for query: %s", query)
            raise

        retrieved_points = response.points

        reranked_points = rerank(
            model=_reranker_model, query=query, points=retrieved_points, limit=limit
        )

        return reranked_points


def warm_up() -> None:
    """Run each local model once so the first request skips the cold start."""
    embed_texts(_model, ["warm up"], show_progress_bar=False)
    _reranker_model.predict([("warm up", "warm up")])
    # BM25 (fastembed) loads on the first sparse query, not at import
    search_summaries("warm up", limit=1)
    logger.info("Retrieval models warmed up")


def main() -> list[models.ScoredPoint]:
    """CLI entry point: parse a query and limits, run retrieve(), return the results."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser()
    (parser.add_argument("query"))
    parser.add_argument("--limit", type=int, default=10)

    args = parser.parse_args()
    retrieved_points = retrieve(
        query=args.query,
        limit=args.limit,
    )

    return retrieved_points


if __name__ == "__main__":
    print(main())
