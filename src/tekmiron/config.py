"""Define shared model, provider, and vector-store configuration."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
UPLOADS_DIR = PROJECT_ROOT / "data" / "uploads"
SCHEMA_PATH = Path(__file__).parent / "db" / "schema.sql"

AGENT_MODEL = os.getenv("AGENT_MODEL", "qwen/qwen3.6-flash")
# Off by default: on 18 thinking-heavy dev questions, "none" got 17/18 (37 s -> 7.5 s
# average, no token cutoffs) against 18/18 with thinking on. Set it empty for the
# model default. Other models differ: glm-5.3-flash only accepts max/high/low and
# needs "high", because its default can use the whole max_tokens budget on thinking.
AGENT_REASONING_EFFORT = os.getenv("AGENT_REASONING_EFFORT", "none") or None
EMPTY_REPLY_RETRIES = 2  # extra model calls when a reply has no text and no tool call
JUDGE_MODEL = "qwen/qwen3-235b-a22b-2507"
# Pinned: the "~z-ai/glm-flash-latest" alias moves to whatever model is newest (it resolved to this one on 2026-11-14).
FLASH_MODEL = "z-ai/glm-5.3-flash"
DOCUMENT_SUMMARY_MODEL = FLASH_MODEL
EXCEL_CLEANUP_MODEL = FLASH_MODEL
EXCEL_TOOL_MODEL = FLASH_MODEL
CONTEXTUAL_ENRICHMENT_MODEL = FLASH_MODEL
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"
RERANK_MODEL_NAME = "BAAI/bge-reranker-base"

RETRIEVAL_LIMIT = 50
RETRIEVAL_PREFETCH_LIMIT = 50
RERANK_LIMIT = 10
MAX_SQL_ROWS = 50
SHEET_PREVIEW_ROWS = 50  # rows per sheet in the raw vs cleaned view
# Model-written SQL runs on the shared server: cap its RAM and CPU.
DUCKDB_MEMORY_LIMIT = "1GB"
DUCKDB_THREADS = 2
SQL_TIMEOUT_S = 10
MAX_MESSAGE_CHARS = 2000
MAX_THREAD_ID_CHARS = 100
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_MAX_RETRIES = 3
OPENROUTER_TIMEOUT = 60

QDRANT_HOST = os.getenv("QDRANT_HOST", "localhost")
QDRANT_PORT = int(os.getenv("QDRANT_PORT", "6336"))
QDRANT_CHUNKS_COLLECTION = "rag-chunks"
QDRANT_SUMMARIES_COLLECTION = "rag-summaries"
# Must match EMBEDDING_MODEL_NAME's output dimension.
QDRANT_DENSE_VECTOR_SIZE = 384
# Keycloak group paths allowed to read a document, by file stem; unlisted documents use the default.
ACCESS_GROUPS = ["/Employees", "/HR"]
DEFAULT_ACCESS = ["/Employees", "/HR"]
DOCUMENT_ACCESS = {"Salary_Bands_2026": ["/HR"], "Employee_Directory": ["/HR"]}
ADMIN_ROLE = "rag-admin"
# Admin metrics pages: how far back and how many rows they show; a turn with this many searches is flagged.
ADMIN_DAYS = 14
ADMIN_ROWS = 20
MANY_SEARCHES = 3
VLM_MODEL = "google/gemini-2.5-flash"

ENRICHMENT_MAX_WORKERS = 8
ENRICHMENT_MAX_DOCUMENT_CHARS = 200_000

SUFFICIENCY_MODEL = "qwen/qwen3-235b-a22b-2507"
SUFFICIENCY_ACCEPT_ABOVE = 0.8
SUFFICIENCY_REJECT_BELOW = 0.3
SEARCH_CALL_LIMIT = 4
TABLE_CALL_LIMIT = 3
# Model calls per turn; a normal answer uses 2-4. Past SEARCH_CALL_LIMIT the model
# only gets an error message and can keep trying, so this is what ends such a turn.
MODEL_CALL_LIMIT = 6
# off by default: no measured accuracy gain, +50% latency (docs/retrieval-experiments.md). Set SUFFICIENCY_ENABLED=1 to enable
SUFFICIENCY_ENABLED = os.getenv("SUFFICIENCY_ENABLED", "0") == "1"
# set FAITHFULNESS_ENABLED=0 to skip the DeepEval faithfulness score in e2e runs
FAITHFULNESS_ENABLED = os.getenv("FAITHFULNESS_ENABLED", "1") == "1"

DATABASE_URL = os.environ["DATABASE_URL"]

VERIFIER_MODEL = FLASH_MODEL
VERIFIER_TIMEOUT_MS = 30000  # not a hard limit on the whole call: a call took 14 s at 5000

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6386/0")
INGEST_VISIBILITY_TIMEOUT_S = int(os.getenv("INGEST_VISIBILITY_TIMEOUT_S", "3600"))  # longer than any ingestion job, or Redis runs it twice

KEYCLOAK_ISSUER = os.getenv(
    "KEYCLOAK_ISSUER", "http://localhost:8086/realms/tekmiron"
).rstrip("/")
# Where the API downloads signing keys; in Docker it reaches Keycloak by service name, not by the issuer's localhost.
KEYCLOAK_JWKS_URL = os.getenv(
    "KEYCLOAK_JWKS_URL", f"{KEYCLOAK_ISSUER}/protocol/openid-connect/certs"
)
KEYCLOAK_AUDIENCE = os.getenv("KEYCLOAK_AUDIENCE", "rag-api")
KEYCLOAK_SWAGGER_CLIENT_ID = os.getenv("KEYCLOAK_SWAGGER_CLIENT_ID", "rag-swagger")
UI_ORIGIN = os.getenv("UI_ORIGIN", "http://localhost:5173")
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "30"))
