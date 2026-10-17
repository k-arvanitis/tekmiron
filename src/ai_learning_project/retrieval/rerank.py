from qdrant_client.models import ScoredPoint
from sentence_transformers import CrossEncoder

from ai_learning_project.config import RERANK_MODEL_NAME


def load_reranker() -> CrossEncoder:
    return CrossEncoder(RERANK_MODEL_NAME)


def rerank(
    model: CrossEncoder, query: str, points: list[ScoredPoint], limit: int
) -> list[ScoredPoint]:

    pairs = [
        (query,
         f'{p.payload["meta"]["origin"]["filename"]}\n{p.payload["vector_text"]}')
        for p in points
    ]
    scores = model.predict(pairs)

    ranked = sorted(zip(points, scores),
                    key=lambda pair: pair[1], reverse=True)

    return [
        point.model_copy(update={"score": float(score)})
        for point, score in ranked[:limit]
    ]
