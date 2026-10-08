# TODO

## 1. Finish retrieval evaluation
- [ ] Quote audit: check that every gold quote has a chunk with >= 0.9 overlap in the index; run after each re-ingestion
- [ ] Agent-level coverage for the 18 cross-document questions: 3 runs each, score the union of chunks from all searches
- [ ] Use that result to decide whether `RERANK_LIMIT` (now 10) should change
- [ ] Watch `ns_crossdoc_7`: query wording, not decomposition
- [ ] Housekeeping in `eval/evaluation.py`: delete dead helpers, add the eval name to run file names, add `--eval all` with a scorecard
- [ ] Record git commit, resolved model names and prompt version in every run file

## 2. Evaluate the answers
- [ ] Save a full trace per question: answer, tool calls, retrieved sources, `finish_reason`
- [ ] Answer judge (correct / abstained / incorrect), checked against 20-30 hand labels
- [ ] Grounding checks: cited sources contain the gold evidence; judge-based citation support
- [ ] `empty` status and `finish_reason` logging (provider errors return an empty answer)

## 3. Later
- [ ] Permissions and personas (10 denied questions)
- [ ] Tracing tool (Langfuse or LangSmith)
- [ ] More gold data: near-miss unanswerable questions, several chunks from one document, 3+ chunks
- [ ] Pin the model version (`z-ai/glm-5.3-flash`) instead of the `-latest` alias
- [ ] Table citations as a product feature
- [ ] Scanned invoices: keep label and value together (use the OCR text of picture children, or rebuild rows by position)
- [ ] Fix or remove the stale `tests/test_duckdb_store.py`
