"""Stop retriever.py from loading real models or connecting to Qdrant when a test imports it."""

from unittest.mock import MagicMock

from tekmiron.retrieval import embeddings, rerank, vector_store

embeddings.load_embedding_model = MagicMock()
rerank.load_reranker = MagicMock()
vector_store.get_qdrant_client = MagicMock()
