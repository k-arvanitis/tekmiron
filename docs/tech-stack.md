# Tech stack

| Layer | Technology | Why |
|---|---|---|
| Agent | LangGraph `create_agent`, `qwen/qwen3.6-flash` via OpenRouter | Two read-only tools and middleware for call limits, citation relabeling and empty-reply retry; thinking off for speed |
| Helper LLM | `z-ai/glm-5.3-flash` | Summaries, context sentences, sheet cleanup, table SQL and the answer checker: many cheap calls |
| Figures | `google/gemini-2.5-flash` | Describes charts and diagrams so they are searchable |
| Parsing | Docling (layout, OCR, tables), LibreOffice for page previews | One pipeline for scans, Word and PowerPoint; page and box positions feed the highlight |
| Chunking | Docling hybrid chunker, 320 tokens, plus a context sentence | Respects headings and tables; the sentence says where the chunk sits in its document |
| Embeddings | `BAAI/bge-small-en-v1.5` (384 d), local | Small enough to run on CPU; single-document recall@10 is 1.000 on the gold set |
| Vector store | Qdrant with dense and BM25 vectors, `allowed_groups` payload index | Hybrid search in one query and group filtering in the same call |
| Reranker | `BAAI/bge-reranker-base`, local | Reads the query against the file name and each chunk's context sentence; lifted multi-document MRR from 0.338 to 0.475 |
| Tables | DuckDB, in memory per question | Sandboxed SQL with hard memory, thread and time limits |
| Data | PostgreSQL 18 | Registry, chats, audit log, turn log, LangGraph checkpoints |
| Queue and limits | Redis, Celery (solo pool) | Background ingestion with crash recovery; 30 requests per minute per user |
| Auth | Keycloak, OIDC with PKCE | Groups and the `rag-admin` role come from verified token claims |
| Observability | `turn_log` table, LangSmith | Metrics without question text; traces for debugging |
| Frontend | React 19, Vite, Tailwind 4, shadcn/ui | Streaming chat, citation viewer with highlight boxes, document and sheet inspectors |
| Quality | pytest (364 tests), vitest (27), ruff, GitHub Actions | External services are mocked; CI runs lint, tests and the frontend build |
