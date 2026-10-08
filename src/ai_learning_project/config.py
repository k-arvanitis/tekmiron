"""Define shared model, provider, and vector-store configuration."""

from pathlib import Path

# config.py -> ai_learning_project -> src -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

AGENT_MODEL = "~z-ai/glm-flash-latest"
DOCUMENT_SUMMARY_MODEL = "~z-ai/glm-flash-latest"
EXCEL_CLEANUP_MODEL = "~z-ai/glm-flash-latest"
EXCEL_TOOL_MODEL = "~z-ai/glm-flash-latest"
CONTEXTUAL_ENRICHMENT_MODEL = "~z-ai/glm-flash-latest"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"
RERANK_MODEL_NAME = "BAAI/bge-reranker-base"

RETRIEVAL_LIMIT = 20
RETRIEVAL_PREFETCH_LIMIT = 50
RERANK_LIMIT = 10
MAX_SQL_ROWS = 50
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_MAX_RETRIES = 3
OPENROUTER_TIMEOUT = 60

QDRANT_HOST = "localhost"
QDRANT_PORT = 6335
QDRANT_CHUNKS_COLLECTION = "rag-chunks"
QDRANT_SUMMARIES_COLLECTION = "rag-summaries"
# Must match EMBEDDING_MODEL_NAME's output dimension.
QDRANT_DENSE_VECTOR_SIZE = 384
VLM_MODEL = "google/gemini-2.5-flash"

ENRICHMENT_MAX_WORKERS = 8
ENRICHMENT_MAX_DOCUMENT_CHARS = 200_000
