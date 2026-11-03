"""Define shared model, provider, and vector-store configuration."""

import os
from pathlib import Path

# config.py -> ai_learning_project -> src -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

AGENT_MODEL = os.getenv("AGENT_MODEL", "qwen/qwen3.6-flash")
# None = model default. glm-5.3-flash needs "high": it only accepts max/high/low and
# defaults to max, where the thinking can use the whole max_tokens budget and return
# an empty answer. qwen3.6-flash takes no effort levels.
AGENT_REASONING_EFFORT = os.getenv("AGENT_REASONING_EFFORT") or None
EMPTY_REPLY_RETRIES = 2  # extra model calls when a reply has no text and no tool call
JUDGE_MODEL = "qwen/qwen3-235b-a22b-2507"
DOCUMENT_SUMMARY_MODEL = "~z-ai/glm-flash-latest"
EXCEL_CLEANUP_MODEL = "~z-ai/glm-flash-latest"
EXCEL_TOOL_MODEL = "~z-ai/glm-flash-latest"
CONTEXTUAL_ENRICHMENT_MODEL = "~z-ai/glm-flash-latest"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"
RERANK_MODEL_NAME = "BAAI/bge-reranker-base"

RETRIEVAL_LIMIT = 50
RETRIEVAL_PREFETCH_LIMIT = 50
RERANK_LIMIT = 10
MAX_SQL_ROWS = 50
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_MAX_RETRIES = 3
OPENROUTER_TIMEOUT = 60

QDRANT_HOST = "localhost"
QDRANT_PORT = 6336
QDRANT_CHUNKS_COLLECTION = "rag-chunks"
QDRANT_SUMMARIES_COLLECTION = "rag-summaries"
# Must match EMBEDDING_MODEL_NAME's output dimension.
QDRANT_DENSE_VECTOR_SIZE = 384
VLM_MODEL = "google/gemini-2.5-flash"

ENRICHMENT_MAX_WORKERS = 8
ENRICHMENT_MAX_DOCUMENT_CHARS = 200_000

SUFFICIENCY_MODEL = "qwen/qwen3-235b-a22b-2507"
SUFFICIENCY_ACCEPT_ABOVE = 0.8
SUFFICIENCY_REJECT_BELOW = 0.3
SEARCH_CALL_LIMIT = 4
TABLE_CALL_LIMIT = 3
MODEL_CALL_LIMIT = 10  # model calls per turn; a normal answer uses 2-4
# off by default: no measured accuracy gain, +50% latency (docs/retrieval-experiments.md). Set SUFFICIENCY_ENABLED=1 to enable
SUFFICIENCY_ENABLED = os.getenv("SUFFICIENCY_ENABLED", "0") == "1"
# set FAITHFULNESS_ENABLED=0 to skip the DeepEval faithfulness score in e2e runs
FAITHFULNESS_ENABLED = os.getenv("FAITHFULNESS_ENABLED", "1") == "1"
