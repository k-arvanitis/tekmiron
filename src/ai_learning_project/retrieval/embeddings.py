"""Embedding model loading and text encoding."""

from sentence_transformers import SentenceTransformer

from ai_learning_project.config import EMBEDDING_MODEL_NAME


def load_embedding_model() -> SentenceTransformer:
    return SentenceTransformer(EMBEDDING_MODEL_NAME)


def embed_texts(
    model: SentenceTransformer,
    texts: list[str],
    batch_size: int = 32,
    show_progress_bar: bool = True,
):
    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=show_progress_bar,
    )

    return embeddings
