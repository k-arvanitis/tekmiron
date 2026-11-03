# TODO

## Future API work

- [ ] Retain original uploads in permanent storage and preserve original filenames in document metadata; use stable document IDs to link citations to files.
- [ ] `GET /v1/documents`: list uploaded documents and their processing status.
- [ ] `GET /v1/documents/{document_id}`: return document metadata.
- [ ] `GET /v1/documents/{document_id}/file`: serve the original file for viewing or download.
- [ ] Preserve exact evidence quotes and answer-block-to-passage links for citation-specific highlighting in the source viewer.
- [ ] Table citations with row highlighting (stage 1 done: table results are citable sources with the SQL and raw result). Stage 2: keep the original sheet row in the DuckDB tables (`_row`; `ingest_excel` drops it at `reset_index`; patch in place, re-ingesting calls the cleanup model), make the SQL tool select it for lookups, add structured fields (sheet, columns, matched rows, SQL) to `Source`/`CitedSource`/`CitedPassage`, show the real file name with extension (needs the retained upload). Known limits: a join cites only the first table; the quote check proves the answer matches the SQL result, not that the SQL was right; aggregates have no single row to highlight.
- [ ] `DELETE /v1/documents/{document_id}`: delete the original file, processed artifacts and indexed records.
- [ ] Add persistent conversation storage before exposing conversation-management routes.
- [ ] `GET /v1/conversations`: list previous chats.
- [ ] `GET /v1/conversations/{thread_id}/messages`: restore conversation history.
- [ ] `DELETE /v1/conversations/{thread_id}`: delete a conversation and its saved state.
- [ ] If ingestion moves to background jobs: return `202 Accepted` with a job ID from uploads and add `GET /v1/ingestion-jobs/{job_id}` for status.
- [ ] Before multi-user deployment, enforce authentication and ownership checks on document and conversation access.

Suggested order: retain originals, add document listing and file retrieval, then add conversation routes when persistent history is available.

## 1. Finish retrieval evaluation
- [ ] Quote audit: check that every gold quote has a chunk with >= 0.9 overlap in the index; run after each re-ingestion
- [ ] Agent-level coverage for the 18 cross-document questions: 3 runs each, score the union of chunks from all searches
- [ ] Use that result to decide whether `RERANK_LIMIT` (now 10) should change
- [ ] Watch `ns_crossdoc_7`: query wording, not decomposition
- [ ] Housekeeping in `eval/evaluation.py`: delete dead helpers, add the eval name to run file names, add `--eval all` with a scorecard
- [ ] Record git commit, resolved model names and prompt version in every run file

## 2. Evaluate the answers
- [ ] Save a full trace per question: answer, tool calls, retrieved sources, `finish_reason`
- [x] Answer judge (done 2026-10-12, see docs/handoff.md; ~15 disagreements reviewed by hand, no 20-30 label set)
- [ ] Grounding checks: cited sources contain the gold evidence; judge-based citation support
- [ ] `empty` status and `finish_reason` logging (provider errors return an empty answer)

## 3. Later
- [ ] Harden the Excel tool: safely extract `run_sql` arguments, add execution status to `TableArtifact`, and reject answers unless SQL ran successfully
- [ ] Permissions and personas (10 denied questions)
- [ ] Tracing tool (Langfuse or LangSmith)
- [ ] More gold data: near-miss unanswerable questions, several chunks from one document, 3+ chunks
- [ ] Pin the model version (`z-ai/glm-5.3-flash`) instead of the `-latest` alias
- [ ] Table citations as a product feature
- [ ] Scanned invoices: keep label and value together (use the OCR text of picture children, or rebuild rows by position)
- [ ] Fix or remove the stale `tests/test_duckdb_store.py`
- [ ] Agent returned an empty answer on `ns_crossdoc_11` (2026-10-12 e2e run, status `empty` after 2 searches): find why
- [ ] MMR (diversity-aware selection after the reranker, relevance from the cross-encoder score, similarity from dense vectors): only if a failing case shows near-duplicate crowding; the per-document cap lost recall, see docs/retrieval-experiments.md entry 3
