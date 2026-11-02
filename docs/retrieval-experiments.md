# Retrieval and agent experiments

One entry per change: what changed, why, how it was measured, result.
Retrieval evals (`--eval kb`, `--eval kb-multi`) call no LLM, so they are free to repeat.

## 1. Reranker sees the chunk context and file name (2026-10-13)

**Change** ([rerank.py](../src/ai_learning_project/retrieval/rerank.py)): the cross-encoder
scored `(query, content)`. It now scores `(query, "<file name>\n<vector_text>")`, where
`vector_text` is the chunk's `CONTEXT: ...` summary plus its `CONTENT: ...`.

**Why**: ingestion already adds a context sentence to every chunk, and first-stage search
(dense + BM25) embeds it. The reranker then threw it away, so a chunk such as
"Q2 revenue reached £2,050,000, up 10.8%..." never told the reranker it came from the
Q2 Business Review. Queries that name a document could not match it.

**Measured**: same gold set, same retrieval, only the reranker differs.
Rank of each gold chunk for the raw question, no agent involved.

| | MRR | recall@1 | recall@5 | recall@10 | all gold found @10 |
|---|---|---|---|---|---|
| Single-doc (46): old | 0.851 | 0.761 | 0.957 | 0.978 | 0.978 |
| Single-doc: new | 0.865 | 0.761 | 1.000 | 1.000 | 1.000 |
| Multi-doc (17): old | 0.338 | 0.176 | 0.529 | 0.794 | 0.588 |
| Multi-doc: new | 0.475 | 0.294 | 0.706 | 0.882 | 0.765 |

**Biggest moves**: `ns_ocr_4` rank 16 to 2, `ns_crossdoc_12` (17, 7) to (3, 8),
`ns_crosssource_4` 15 to 2, `ns_crossdoc_3` (5, 4) to (2, 1).
**Regressions**: `ns_ocr_13` 1 to 4, `ns_crosssource_7` second chunk 2 to 4,
`ns_date_2` first chunk 6 to 11 (now outside the top 10).
**Not fixed by ranking**: `ns_crossdoc_7` second chunk (Information Security Policy) is
still missing.

**Verdict**: keep. Not yet measured end to end (agent plus judge).

## 2. Agent model (closed in entry 7: `qwen/qwen3.6-flash` adopted without a head-to-head run)

Baseline before this entry: `z-ai/glm-5.3-flash`, reasoning effort `high`, empty-reply
retry. GLM cannot turn reasoning off and defaults to `max`, where reasoning used the whole
8192-token budget on 2 of 5 runs of `ns_crossdoc_11` and the reply came back empty.

Candidate: `qwen/qwen3.6-flash`. Results are added below once measured.

## 3. Per-document cap in the final top 10 (2026-10-14) - not adopted

**Idea**: after reranking, allow at most N chunks per document in the top 10 (backfill from
skipped chunks if fewer than 10 remain), so near-duplicate documents such as the 2025 and
2026 Remote Work Policies cannot crowd each other out.

**Measured**: offline simulation, no code change. Raw question, `retrieve(limit=50)` on the
index with `DOCUMENT:` headers and pool 50, then the cap applied to the reranked list.
Gold quotes found in the top 10, out of 84 (non-spreadsheet):

| No cap | Cap 4 | Cap 3 | Cap 2 |
|---|---|---|---|
| 80 | 78 | 76 | 69 |

Cap 4 gains `ns_date_4` and loses `ns_date_2`, `ns_crossdoc_2`, `ns_crossdoc_12`: the gold
chunk sat lower in the dominant document and the cap evicted it.

**Why it does not help**: pool 50 and the headers already put both documents in the top 10
(`ns_date_2`: 2025 gold chunk at rank 9). On a 112-chunk corpus a question often needs
several chunks from one document, which a cap removes.

**Verdict**: not adopted. MMR is expected to trade relevance for diversity the same way;
kept as a later idea in `todo.md`. Caveat: measured on the raw question, not the agent's
own queries.

## 4. Pool 50, `DOCUMENT:` header, label fixes and any-of gold (2026-10-14)

**Change**:
- `RETRIEVAL_LIMIT` 20 to 50 ([config.py](../src/ai_learning_project/config.py)).
- Every indexed chunk text starts with `DOCUMENT: <title>`. The 19 `enriched_chunks.jsonl` files were patched in place (no LLM calls) and re-indexed; backup in `data/processed_backup_pre_header/`.
- Gold labels: `ns_date_2` lost its 2025 quote (the 2026 chunk alone answers it); `ns_crossdoc_11` uses the Delivery Note chunk with the quantities instead of the 85-character "Reference PO" chunk; `ns_crossdoc_7` accepts any of three InfoSec quotes (password, MFA, incident reporting).
- Eval code: quotes sharing an `any_of_group` count as one requirement, rank = best member ([evaluation.py](../eval/evaluation.py) `_gold_ranks`).

**Why**: gold chunks of cross-document questions never reached the reranker (pool too small), the reranker could not tell near-identical documents apart by title, and some gold quotes were stricter than the question needs.

**Measured**: `--eval kb` and `--eval kb-multi`, raw question, top 10 after rerank, no LLM. Runs `eval/runs/2026-10-14_22-15-33_kb.json` and `2026-10-14_22-18-39_kb-multi.json`. Reference is entry 1 (new reranker input, pool 20, no header, old labels).

| | MRR | recall@5 | recall@10 | all gold @10 | all gold @20 |
|---|---|---|---|---|---|
| Single-doc (46): entry 1 | 0.865 | 1.000 | 1.000 | 1.000 | - |
| Single-doc: now | 0.880 | 1.000 | 1.000 | 1.000 | 1.000 |
| Multi-doc (17): entry 1 | 0.475 | 0.706 | 0.882 | 0.765 | - |
| Multi-doc: now | 0.714 | 0.618 | 0.882 | 0.765 | 1.000 |

recall@5 is not comparable: `ns_date_2` went from 2 to 1 requirements and `ns_crossdoc_7` from 4 to 2.

**Biggest moves** (gold ranks, before to after): `ns_crossdoc_5` second chunk missing to 2, `ns_crosssource_4` 15 to 2, `ns_crossdoc_12` (17, 7) to (7, 9), `ns_crossdoc_2` second chunk 14 to 8, `ns_ocr_4` 16 to 1, `ns_fact_6` missing to 1.
**Regressions**: `ns_crosssource_7` second chunk 2 to 11, `ns_date_4` second chunk 3 to 11, `ns_crossdoc_10` 3 to 5, `ns_fact_16` and `ns_ocr_13` 1 to 3.
**Edited labels**: `ns_date_2` [6], `ns_crossdoc_11` [3, 2], `ns_crossdoc_7` [2, 19] (the best InfoSec alternative is still at rank 19).
**Still outside the top 10**: `ns_crossdoc_7` (19), `ns_crosssource_5` (13), `ns_crosssource_7` (11), `ns_date_4` (11).

**Verdict**: keep. Every gold chunk is now in the top 20 (all gold @20 = 1.000 for both sets; on the 2026-10-10 runs it was 0.978 single-doc and 0.882 multi-doc), and multi-doc MRR rose from 0.475 to 0.714. All gold @10 did not move (0.765), so 4 of 17 multi-doc questions still need a second search or a larger `RERANK_LIMIT`; that is for the sufficiency check and step 8 to decide.

**Caveats**: raw question only, not the agent's own queries (name-keeping prompt rule not measured yet). The run behind entry 1 is not in `eval/runs/`; per-question moves were compared against the 2026-10-10 runs, which used pool 20, no header and the old labels. Part of the multi-doc change comes from the label edits, not retrieval.

## 5. Sufficiency check as a `before_model` hook (2026-10-16)

**Change** ([agent.py](../src/ai_learning_project/agent.py) `check_sufficiency`, [sufficiency.py](../src/ai_learning_project/retrieval/sufficiency.py)): the check was a `wrap_tool_call` hook, graded right after each search. It is now a `before_model` hook. It runs once per step, after all tool calls have finished, and grades the union of chunks from every search so far (`collect_sources`). The verdict goes into `additional_kwargs["sufficiency"] = {"sufficient", "p"}` on each new search message. If insufficient, `SUFFICIENCY_NOTE` is appended to the last one. Any exception fails open: it is logged and the message gets no tag. `jev_score` has `timeout=30` and `raise_for_status()`.

**Why**: the agent issues parallel searches (2 tool calls in one AI message). With `wrap_tool_call`, each check ran before the other result was in state, so it graded only its own 10 chunks. Many of those looked insufficient on their own, though together they answered the question.

**Measured** (live, real Jev and agent; scratch scripts, not saved to `eval/runs/`):

| Question | p, per search (old) | p, union (new) |
|---|---|---|
| `ns_date_4` | 0.15 | 0.82 |
| `ns_crossdoc_7` | 0.09 | 0.82 |

- A LangSmith trace of `ns_date_4` shows a single `check_sufficiency.before_model` after both parallel `tools` steps, tag `sufficient: true, p: 0.83` on both messages, and a correct answer.
- Re-run for the duplicate-message check: p=0.77 (`ns_date_4`) and p=0.80 (`ns_crossdoc_7`). The score varies by a few hundredths between runs; the verdict did not change.
- Answerable question: p=0.94, no note.
- `ns_refusal_1`: p=0.05, note appended, agent gave the refusal sentence.
- Forced always-insufficient run: 4 searches executed, the 5th blocked ("Tool call limit exceeded", `SEARCH_CALL_LIMIT=4`), and the agent still answered.
- Broken Jev URL: logged `HTTPError 404`, run finished, no tag.
- Same-id replacement leaves no duplicate messages (unique message ids and `tool_call_id`s in the final state).
- `tests/test_sufficiency.py` has 9 mocked tests: thresholds, middle-band escalation, error propagation, and the `before_model` cases (note on the last message only, tags on all, `None` on failure and on other tools).

**Verdict**: keep. The end-to-end effect on `evidence_recall`, searches per question and false refusals is not measured yet; that is 8c.

**Caveats**: p was checked on a handful of questions only. `ns_perm_deny_6` was answered via `answer_from_tables` with 0 KB searches, so the check never sees it.

## 6. Sufficiency check on the 25-question failing set: no accuracy gain, switched off (2026-10-16)

**Change**: none to the retrieval. `SUFFICIENCY_ENABLED` and `FAITHFULNESS_ENABLED` switches in [config.py](../src/ai_learning_project/config.py) (read from the environment), the verdict stored per e2e row (`sufficiency`, last search verdict) with `sufficiency_vs_correct` and `sufficiency_disagreements` in the run metrics. The check is **off by default** after this entry.

**Set**: 25 questions, `ns_crossdoc_1..13`, `ns_date_1..6`, `ns_refusal_1..6`. Agent `qwen/qwen3.6-flash`, no reasoning effort, judge `qwen/qwen3-235b-a22b-2507`, faithfulness off. One run per arm (planned two; the batch was stopped after the first pair because the gap was a defect, not noise).

| | check off (`12-07-27`) | check on (`12-24-05`) |
|---|---|---|
| correct | 1.00 (25/25) | 0.84 (21/25) |
| evidence_recall | 1.00 | 0.972 |
| raw_query_recall | 0.944 | 0.944 |
| avg searches | 1.83 | 1.78 |
| wall time (from file timestamps, no per-question timer yet) | ~11 min | ~17 min |

Check-on verdict vs judge: sufficient and correct 16, sufficient and wrong 1 (`ns_crossdoc_3`), insufficient and correct 4, insufficient and wrong 3, no tag 1.

**Why no gain**: with the check off the agent already had every gold chunk (evidence_recall 1.00) and refused all 6 unanswerable questions. The pool-50 and `DOCUMENT:` header changes (entry 4) and the name-keeping prompt rule fixed what the check was built for, and the agent already re-searches on its own (1.8 searches per question). The offline test (Jev AUC 0.91) validated detection, not an end-to-end gain.

**Defect found**: 3 of the 4 extra misses were empty replies on unanswerable questions (`ns_refusal_2`, `_3`, `_6`). The check was right (p 0.04 to 0.06). After `SUFFICIENCY_NOTE` ("search again for any named document with no source here") the model deliberated between searching again and refusing and used the whole `max_tokens` on reasoning: `finish_reason=length`, `reasoning: 8192` of 8194 output tokens, empty reply, and `retry_empty_reply` ran out of budget too. Reruns with the old note: empty in 2 of 6 (`ns_refusal_2` #0, `ns_refusal_6` #1).

**Note rewording (tested in memory only, not saved to `prompts.py`)**: the note gained "If no named document is missing, stop searching and either answer from these sources or, if they do not answer the question, give the refusal sentence." Refusal questions: 1 empty in 9 runs, and that run carried no sufficiency tag, so the note may not have been involved. Answerable questions (`ns_date_4`, `ns_crossdoc_7`, `ns_crossdoc_11`, 2 runs each): 6 of 6 answered, no false refusal.

**Open**: `ns_crossdoc_3` was correct with the check off and wrong with it on (the answer omits the 8 to 12 character minimum length). Both reruns gave the same 386-character answer; not rerun with the check off, so a check effect cannot be separated from variance. The sufficiency-on run mentioned in entry 5 verified behaviour, not accuracy.

**Verdict**: not adopted by default. The code and switch stay (`SUFFICIENCY_ENABLED=1`). Revisit only on a set where the agent fails without it (first search misses). The reworded note is not applied; if the check is enabled again it must be, and the refusal questions rerun.

**Caveats**: 25 questions, one run per arm; latency from wall-clock timestamps; the reworded note was tested on 16 runs.

## 7. Final end-to-end run (2026-10-16)

**Setup**: full e2e, 100 questions (all except persona-denied), agent `qwen/qwen3.6-flash` (no reasoning effort), judge `qwen/qwen3-235b-a22b-2507`, sufficiency check off (entry 6), faithfulness off (contexts stored, scoring can run later on this file). Run `eval/runs/2026-10-16_14-15-18_e2e.json`, 35 min. Before the run, a quote audit checked all 85 non-spreadsheet gold quotes against `data/processed/*/enriched_chunks.jsonl`: 0 unmatched (the index is built from these files; the live collection was not queried).

**Correctness**: answerable rows are graded by the LLM judge (rule: the gold answer is the minimum); unanswerable rows are correct when the reply is exactly the refusal sentence (code check).

| | count | correct | evidence_recall | raw_query_recall | avg searches | avg latency (s) |
|---|---|---|---|---|---|---|
| All | 100 | 0.98 | 0.985 | 0.970 | 1.25 | 13.1 |
| single_doc_factoid | 25 | 0.96 | 1.00 | 1.00 | 1.08 | 10.2 |
| cross_document_compare | 22 | 0.955 | 0.952 | 0.905 | 1.67 | 15.7 |
| table_lookup | 19 | 1.00 | - | - | - | - |
| ocr_extraction | 13 | 1.00 | 1.00 | 1.00 | 1.00 | 9.6 |
| figure_grounding | 8 | 1.00 | 1.00 | 1.00 | 1.13 | 25.4 |
| numeric_reasoning | 7 | 1.00 | - | - | - | 7.0 |
| unanswerable | 6 | 1.00 | - | - | - | 31.6 |

Median latency 9.1 s, worst 78.8 s.

**`ns_sql_12` rerun**: the first attempt failed with a Qdrant `ReadTimeout`. Qdrant's log shows that one request took 8.26 s on the server (others about 1 ms) against the client's 5 s timeout; in the same two minutes one single-item embedding batch in the agent process took 72 s and Qdrant received no requests. Both sides stalled, so the cause is outside Qdrant (not identified; container healthy, 0 restarts). Rerun alone (`2026-10-16_14-40-09_e2e.json`): correct. The run file was patched in place (row replaced, metrics recomputed with the eval code, note added to `notes`); the original is `2026-10-16_14-15-18_e2e.json.orig`. Without the patch: 0.97 with 1 error. Possible hardening, not applied: `timeout=30` on `QdrantClient`.

**Remaining failures** (both `wrong_answer` with the evidence retrieved; the answer covers the question but omits an extra fact in the gold):
- `ns_crossdoc_3` asks how password rotation changed; the answer gives 180 to 90 days, the gold also requires the minimum length change (8 to 12). The same omission in every run seen today.
- `ns_fact_20` asks what drove Ireland's growth; the answer gives the driver, the gold also requires "steady at 9.3% QoQ" (a figure, not a driver).
- Neither the judge rule nor the gold was changed: loosening the rule would hide omissions on every question, and editing the gold after seeing the answer tunes the test to the system.
- `correct_without_evidence`: `ns_crosssource_2` (correct answer, gold chunk not matched); not investigated.

**What moved the numbers since the first e2e runs**

| Change | Kind | Measured effect |
|---|---|---|
| LLM judge instead of text matching (2026-10-12) | measurement | same answers: 0.83 by text match, 0.957 by the judge; 14 of 15 disagreements the judge was right |
| Gold audit (all 110), two golds widened | measurement | - |
| Reranker sees context sentence + file name (entry 1) | retrieval | multi-doc MRR 0.338 to 0.475 |
| Pool 50 + `DOCUMENT:` header (entry 4) | retrieval | multi-doc MRR 0.475 to 0.714; all gold @20 1.00 |
| Labels and any-of gold (step 7) | measurement | evidence metrics only |
| Name-keeping prompt rule | prompt | not measured on its own |
| GLM to Qwen 3.6 flash | model | not measured head-to-head; no empty replies in this run |
| Sufficiency check | agent | no gain on the 25 hardest questions, switched off (entry 6) |

**Verdict**: 0.98 on the gold set. Most of the change in the headline number since the first runs came from fixing the measurement (judge); the measured system gain is retrieval (entries 1 and 4). The share of the retrieval, prompt and model changes in the move from 0.957 (2026-10-12) to 0.98 is not separated: they changed together and each full run was done once. The old real failures (`ns_crossdoc_8`, `ns_crossdoc_11`, `ns_multimodal_3`) all pass; which change fixed each is not traced.

**Caveats**: one run; the gold set was written and audited alongside the system, so 0.98 is not a held-out score.
