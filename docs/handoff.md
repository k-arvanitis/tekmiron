# Eval work handoff

Plan: `docs/eval_plan.md`. Code: `eval/evaluation.py`. Uncommitted, no commits unless asked. Latest status: see "Done 2026-10-12" below.

## How to work with me
- Guide-only tutor mode: do NOT edit any file (code, tests, JSON, docs) unless explicitly told to. For each step explain the problem and why first, then give the fix as a snippet plus where it goes. I apply the edits myself; when I say "check", read the file and review the diff.
- Read-only commands (`ruff check`, `pytest`, `grep`) are fine when I ask you to check. Do not run evals (they run at the end, together).
- Minimal code, no new abstractions, touch only what the step needs, mock external services in tests, uv + ruff.
- Mention (don't remove) pre-existing dead code. `notebooks/test.ipynb` has an old `_retrieve_all`: leave it.

## Done
1. **Fix 1 (doc_id matching)** is in the working tree, **not yet run against Qdrant**. Still to verify: `--eval kb` and `--eval kb-multi` metrics drop or stay flat versus the latest runs in `eval/runs/`, and the mapping lookup never raises `KeyError`. Qdrant moved to port 6336; re-index first: `uv run python -m ai_learning_project.ingestion.indexer data/processed --recreate_collection`.
2. **Fix 2** `_first_gold_rank` returns the min of the single-chunk rank and the adjacent-pair rank. Done (`single = pair = None`, `break` inside each `if`).
3. **Fix 3 (table eval)** done:
   - filter is `q.get("expected_tools") == ["answer_from_tables"]` (27 questions: 19 table_lookup, 7 numeric_reasoning, ns_crossdoc_8)
   - `table_hit` removed; per-question `gold_ranks` (1-based, `None` = missing, crash gives `[None] * len(gold_tables)`)
   - `sql_error` = last `tool_results` entry starts with "SQL error" / "Only a single"
   - `correct` = `_answer_correct(answer, gold_answer)`: gold has numbers means all gold numbers appear in the answer (floats, commas ignored); otherwise normalised substring
   - metrics: `recall_at_1`, `recall_at_3`, `complete_at_5` (same definition as the old `table_hit`; keep `5` in sync with `limit` in `search_tables`), `used_hit`, `sql_error`, `correct`
   - tests: `tests/test_eval_tables.py`, 12 passing, ruff clean. `eval/evaluation.py` has one old ruff warning, `DTZ005` on `datetime.now()` (not ours, left alone).

## Open decisions
- `correct` weak spots: `ns_crossdoc_8` ("about 6%") and `ns_agg_6` (sentence gold). Check them after the first real run. If the rule misfires, add an optional `answer_must_contain` list to those gold questions (a gold-data change, needs explicit OK) or leave them to the LLM judge in step 6.
- Facts: 5 workbooks, 6 sheets, 6 DuckDB tables (1 per sheet, named `<workbook>_<sheet>`). Search indexes one `excel_summary` per sheet.

## Next
4. **Fix 4, abstention:** normalise message content (may be a list or empty) to a string before `.lower()`; add an `"empty"` status.
5. **Fix 5:** merge the routing and abstention evals into one agent pass.
6. **`--eval e2e`** on top of that pass. Per question: routing ok; evidence found (gold quote in the union of retrieved chunks, matched on doc_id; for tables, the gold table in the SQL with a non-error result; the key values of the gold row appear in `tool_results`); answer correct (code match for numbers/short strings, LLM judge otherwise, validated on 20-30 hand labels); status answered/abstained/error. Tag failures: wrong route, evidence missed, evidence present but wrong answer, correct without evidence.
7. **Metrics split by source type**, derived in code, no JSON change: spreadsheet (.xlsx/.csv via `eval/doc_id_mapping.json`) vs table-inside-PDF (`metadata.modality_focus == "table"` with a PDF source).
8. **One run file per eval**, eval name in the file name. Add `--eval all` only if still wanted after e2e.
9. Finally: run the evals (fix 1 verification first), compare with old runs.

## Done 2026-10-11
- Retrieval metrics added to e2e (`evidence_recall`, `gold_ranks`, `raw_query_recall`, `chunks_retrieved`, `search_calls`, `table_found`, `result_has_values`, `correct_with_evidence` / `correct_no_evidence`, per `question_type` and `source_type`). Tests pass (31).
- Run `eval/runs/2026-10-11_01-37-37_e2e.json`: correct 0.83, evidence_recall 0.90, raw_query_recall 0.89. Retrieval is good; `cross_document_compare` is weakest (recall 0.81).
- Scorer understates `correct`: `figure_grounding` 0.62 (recall 1.0), long/paraphrased golds fail the substring match, `ns_agg_4` / `ns_agg_8` have `result_has_values` false. Not yet verified, I only read answer prefixes.

## Plan from 2026-10-11 (status 2026-10-12: items 1, 2, 5 done; 3, 4, 6 still open)
1. **LLM judge** for the no-digit golds, validated on 20-30 hand labels. Run it first; the decisions below depend on its numbers.
2. **Scorer artifacts:** `figure_grounding` gold has rounded + unrounded numbers (`ns_multimodal_1`, `_2`), so "all gold numbers" fails; fix the rule or add `answer_must_contain` (gold-data change, needs OK). Check raw `tool_results` for `ns_agg_4` / `_8` (number format vs `_numbers`).
3. **Re-read the remaining failures** after 1-2, then match each to a fix:
   - **Prompt (try first):** `ns_crosssource_2` skipped `search_knowledge_base` -> tell the agent to call both tools when a question mixes spreadsheet and document facts. `ns_fact_10` agent query missed what the raw question found -> keep the user's key terms/names in the search query. Cross-document -> search each document separately. `ns_crossdoc_11` empty final answer -> check whether the model stops after a tool call (may be a loop bug, not capability).
   - **Retriever (only if cross-document recall stays low after the judge):** larger `RERANK_LIMIT` or a second retrieval pass per document.
   - **Model (last):** only if failures remain with `evidence_found` true and a wrong answer. Check `ns_crossdoc_8` table descriptions first (wrong table: forecast vs actual UK). A bigger model costs more on every run.
4. Real failures to keep: `ns_crossdoc_8`, `ns_crossdoc_11`, `ns_crosssource_2`, `ns_fact_6`, `ns_crossdoc_7`.
5. Ignore spreadsheet `evidence_recall` (0.38): it averages only the 4 mixed questions that call `search_knowledge_base`.
6. Fix 1 (doc_id matching) still unverified against Qdrant; run `--eval kb` and `--eval kb-multi` and compare with the old runs.

## Done 2026-10-12 (LLM judge + faithfulness)
Working mode changed today: I asked for the judge, the gold audit and the e2e faithfulness wiring to be implemented directly. Default stays guide-only unless told otherwise.

**Correctness judge**
- `JUDGE_MODEL = "qwen/qwen3-235b-a22b-2507"` (config.py), `JUDGE_PROMPT` (prompts.py, rule: the reference is the minimum, never read "only" into it), `Verdict` / `_judge` / `evaluate_judge` in evaluation.py.
- `uv run python eval/evaluation.py "notes" --eval judge --run <e2e run file> [--ids a b c]` re-judges a saved e2e run without the agent (cents per run). Output has `code_correct`, `judge_correct`, `judge_reasoning`, `agreement`, `disagreements`.
- `evaluate_e2e` now takes `correct` from the judge for answerable rows (+ `judge_reasoning`); unanswerable rows stay `status == "abstained"` and skip the judge. `code_correct` is gone from e2e rows. `_answer_correct` is still used by the table eval (`--eval excel`).
- Full judge run on the 2026-10-11 e2e file: `eval/runs/2026-10-12_20-03-05_judge.json`. Judge 0.957 vs code match 0.819, agreement 0.84. All 15 disagreements read by hand: 14 judge right (code match failed on format/paraphrase), 1 judge wrong (`ns_crosssource_7`, hallucinated reasoning). Real agent failures: `ns_crossdoc_8` (wrong forecast), `ns_crossdoc_11` (empty answer), `ns_multimodal_3` (added percentages the gold forbids). The ~79 rows where both say correct were NOT spot-checked.
- The old 0.83 and the "weak spots" (`figure_grounding`, `cross_document_compare`) were mostly code-match false negatives.

**Gold audit (all 110 checked against raw files / processed markdown)**
- Spreadsheet golds recomputed with pandas: all correct. Text/OCR golds checked against the documents: all correct except two incomplete ones, now widened (MFA applies to customer data, production access, finance records, employee records): `ns_fact_5`, `ns_crossdoc_4`.
- Left alone: duplicates `ns_fact_6`/`ns_fact_14` and `ns_fact_3`/`ns_fact_16`; `ns_crossdoc_8` says "about 6%" (data: 5.94%).

**Abstention:** `_answer_status` now requires the reply to be exactly the refusal sentence (lowercased, trimmed, final period dropped). Two new cases in `tests/test_eval_abstention.py`.

**Faithfulness (DeepEval, wired into `evaluate_e2e`, never run on the full set)**
- `_contexts(artifacts)`: KB chunk texts + "SQL: ... / Result: ..." per table call, stored as `contexts` in every row.
- `_faithfulness(question, answer, contexts)`: `FaithfulnessMetric`, `penalize_ambiguous_claims=True` (default counts borderline as a pass, which hides unsupported claims), `async_mode=False`, `include_reason=False`, same judge model, telemetry opt-out set in code. Returns score + `unsupported_claims` (claim, verdict, reason).
- Runs only for answerable rows with status `answered` and non-empty contexts; own try/except, a failure leaves the row intact. `_e2e_summary` has `faithfulness` (mean).
- Notebook check on one KB row: 10 chunks, 44 truths, 3 claims, score 1.0, no citation markers in claims, 2m40s including the agent run.
- DeepEval makes 3 LLM calls per row (truths, claims, verdicts), 4 with `include_reason`. Prompt templates are `.txt` files under `deepeval/metrics/faithfulness/templates/`.
- `deepeval>=4.2.8` is in main dependencies, not pinned and not in an eval group. Pin it (`==`) so templates can't change between runs.
- 83 tests pass; ruff only reports the old `DTZ005`.

**Run in progress when this was written:** full e2e (agent + judge + faithfulness inside e2e) started 2026-10-12 21:49 in tmux session `e2e`, log `eval/runs/e2e_run.log`. The run file `eval/runs/<timestamp>_e2e.json` appears only when it finishes; check with `tmux attach -t e2e` or `tail -f eval/runs/e2e_run.log`. If it died, nothing was saved.

**Decision pending (next chat start here)**
- A full e2e run (agent + judge + faithfulness) costs about $0.35-0.50 but may take 1.5-3 hours, and `evaluate_e2e` writes the run file only at the end (a crash loses everything). Recommended: remove the faithfulness block from `evaluate_e2e` (keep `contexts`) and add `--eval faithfulness --run <file>` that scores the stored contexts offline. Current run files have no `contexts`, so faithfulness cannot be run on them; it needs one new e2e run first.
- Run detached: `tmux new-session -d -s e2e 'uv run python eval/evaluation.py "e2e: llm judge" --eval e2e 2>&1 | tee eval/runs/e2e_run.log'`. Needs Qdrant up (`docker compose up -d`) and `OPENROUTER_API_KEY` in `.env`.

**After the e2e run**
1. Compare `correct_with_evidence` / `correct_no_evidence` with the old 0.843 / 0.636.
2. Spot-check ~8 rows where judge and code match both said correct; re-run `ns_crosssource_7` (judge flake?).
3. Hand-check ~10 faithfulness scores, starting with `correct_without_evidence` rows.
4. README: metric table (method per metric: code / custom judge / DeepEval), judge-vs-human agreement, why not Ragas (no commit since 2026-02-24, 50 deps, LangChain wrapper for OpenRouter) and why custom correctness.
5. Then the failure fixes under "Plan from 2026-10-11" item 3 (prompt first).

## Status 2026-10-15: retrieval fixes, steps 1-7 (next chat starts here)
Working mode: discuss first, no code edits unless asked. The sufficiency middleware (`agent.py` `check_sufficiency`, `retrieval/sufficiency.py`) is written by the user; guide, do not implement. There is no project `CLAUDE.md`; rules come from the global one.

**Done**
- Steps 1-6 as in the memory note `retrieval-fixes-2026-10`: pool 50, `DOCUMENT:` header (backup in `data/processed_backup_pre_header/`, untracked, no .gitignore decision yet), per-document cap rejected (entry 3), name-keeping prompt rule, multi-query dropped, sufficiency check implemented by the user (not yet verified end to end).
- Step 7 labels (`eval/northstar_gold_questions.json`):
  - `ns_date_2`: 2025 "Archived policy" quote removed (2026 chunk alone answers it).
  - `ns_crossdoc_11`: Delivery Note quote replaced by the quantities chunk ("Laptop, standard config, Qty Delivered = 12 all good. ...").
  - `ns_crossdoc_7`: password quote grouped with the MFA quote and the four-hour incident reporting quote (`"any_of_group": "isp_requirement"`).
  - `ns_crossdoc_5`, `ns_fact_10`: left unchanged on purpose. Both questions name their source document ("according to ..."), so the Annual Strategy deck is not an acceptable alternative. Revisit only if asked.
- Step 7 any-of code (`eval/evaluation.py`): `_gold_ranks` returns one rank per requirement (quotes sharing `any_of_group` collapse to the best rank); `_retrieve_all` keeps all gold keys (`{**g, "quote": ...}`). New `tests/test_eval_gold_ranks.py`, 4 tests. 91 tests pass, ruff only the old `DTZ005`.
- Every edited quote has a >= 0.9 overlap chunk in the index (checked for the 3 edited questions only, not all 110).

**Baseline measured** (raw question, top 10 after rerank; runs `eval/runs/2026-10-14_22-15-33_kb.json` and `2026-10-14_22-18-39_kb-multi.json`, notes "pool 50, DOCUMENT headers, any-of labels")

| | MRR | recall@5 | recall@10 | all gold @10 | all gold @20 |
|---|---|---|---|---|---|
| Single-doc (46), entry 1 | 0.865 | 1.00 | 1.00 | 1.00 | - |
| Single-doc, now | 0.880 | 1.00 | 1.00 | 1.00 | 1.00 |
| Multi-doc (17), entry 1 | 0.475 | 0.706 | 0.882 | 0.765 | - |
| Multi-doc, now | 0.714 | 0.618 | 0.882 | 0.765 | 1.00 |

- recall@5 is not comparable: the number of requirements changed (`ns_date_2` 2 to 1, `ns_crossdoc_7` 4 to 2 requirements).
- Still outside the top 10 (gold_ranks): `ns_crossdoc_7` [2, 19], `ns_crosssource_5` [2, 13], `ns_crosssource_7` [1, 11] (was 2), `ns_date_4` [1, 11] (was 3).
- Big gains: `ns_crossdoc_5` second chunk missing to 2, `ns_crosssource_4` 15 to 2, `ns_crossdoc_12` [17, 7] to [7, 9], `ns_ocr_4` 16 to 1, `ns_fact_6` missing to 1. Small regressions: `ns_crossdoc_10` 3 to 5, `ns_fact_16` and `ns_ocr_13` 1 to 3.
- Comparison caveats: the 10-13 run behind entry 1 is not in `eval/runs/`; old labels differ; raw question only (says nothing about the agent's own queries).
- Decision: no offline `RERANK_LIMIT` simulation (recall at any k is readable from `gold_ranks`; the real cost is LLM context noise, which only an agent run measures). Test `RERANK_LIMIT` in step 8 only if missing evidence remains after the sufficiency check.

**Still open in step 7**
1. Write entry 4 in `docs/retrieval-experiments.md` (change: pool 50, headers, labels and any-of; the table above; the four questions still outside top 10; verdict). Also close entry 2 (agent model) or keep it marked in progress.
2. Optional: quote audit of all 110 gold quotes against the index (free, no LLM); run right before the final e2e.

**Step 8 plan, verify check per step**
- 8a. Verify the sufficiency middleware in the notebook. Check: verdict logged per search; note appended when one side is missing; 5th search blocked (`SEARCH_CALL_LIMIT=4`) and the final answer is sensible; a Jev failure fails open. Add a mocked pytest for the 0.8 / 0.3 / escalate branches and the fail-open path.
- 8b. Store the sufficiency verdict per search in the e2e rows (small change in `evaluation.py`, user decides who writes it), so it can be compared with the judge's `correct` flag.
- 8c. Run the failing set at least twice (cross-doc and date questions plus the 6 unanswerable). Compare `evidence_recall`, `raw_query_recall`, searches per question, latency, false refusals. Check: both runs saved in `eval/runs/`, table logged in the experiments doc, verdict-vs-judge disagreements listed for hand review.
- 8d. Model comparison (`z-ai/glm-5.3-flash` vs `qwen/qwen3.6-flash`) on the same set, same number of runs, changing only the agent model; log cost and latency.
- 8e. One full e2e on the final setup (agent + judge; faithfulness only if the offline-scoring change from "Decision pending" above is made). Estimated $0.35-0.50 and 1.5-3 h; run in tmux (see above). Run the quote audit first.
- Optional retune: Jev thresholds (0.8 / 0.3) on about 100 labeled items, following the paper's rule (most permissive tau within 2 points of accuracy loss).

**Housekeeping (separate small commits, nothing committed yet)**
- Revert unrelated reformatting in `enrichment.py` (moved `import logging`, re-wrapped lines).
- Decide `.gitignore` for `data/processed_backup_pre_header/`.
- `HINT_PREFIX` in `agent.py` duplicates the start of the string used in `add_source_hints`.
- Pin `deepeval` (`==`); fix or remove stale `tests/test_duckdb_store.py`.

## Status 2026-10-16: step 7 closed, step 8a done (next chat starts here)
Working mode unchanged: discuss first, no code edits unless asked; the sufficiency middleware is written by the user (guide, do not implement). Exception this session: I wrote `tests/test_sufficiency.py` on request. No commits made.

**Step 7: closed**
- Entry 4 in `docs/retrieval-experiments.md` checked against the four `eval/runs/*kb*.json` files: every number matches (table, rank moves, `ns_crossdoc_2` second chunk 14 to 8, old all-gold@20 0.978 single / 0.882 multi). Text still the user's to approve.
- Entry 2 (agent model) stays "in progress" until 8d.
- Optional quote audit of all 110 gold quotes: still open, run right before 8e.

**Step 8a: done (middleware verified)**
- `retrieval/sufficiency.py`: `jev_score` has `timeout=30` + `raise_for_status()` and returns a float; `is_sufficient` returns `(bool, p)`.
- `agent.py` `check_sufficiency` is now `@before_model` (was `@wrap_tool_call`). Reason: the agent issues parallel searches (2 tool calls in one AI message); each `wrap_tool_call` check ran before the other result was in state, so it graded only its own 10 chunks. Evidence: `ns_date_4` live p=0.15 vs 0.82 on the union; `ns_crossdoc_7` 0.09 vs 0.82. Now one check per step on `collect_sources(state["messages"])`.
- Behaviour: reads the trailing `search_knowledge_base` ToolMessages (skips `status == "error"`), grades once, writes `additional_kwargs["sufficiency"] = {"sufficient", "p"}` onto each new search message, appends `SUFFICIENCY_NOTE` to the last one if insufficient, logs `Sufficiency p=.. sufficient=.. searches=N`. Fail-open: any exception logs and returns `None` (no `sufficiency` key = check failed).
- Live checks (scratch scripts, real Jev + agent): answerable p=0.94 no note; `ns_refusal_1` p=0.05 note then refusal sentence; forced always-insufficient run: 4 searches executed, 5th blocked ("Tool call limit exceeded"), agent still answered; broken Jev URL: logged `HTTPError 404`, run finished, no tag.
- LangSmith (project `northstar-rag`, `LANGSMITH_TRACING=true` in `.env`): trace of `ns_date_4` shows one `check_sufficiency.before_model` after both parallel `tools` steps, tag `sufficient: true, p: 0.83` on both tool messages, correct answer. `additional_kwargs` is visible under step Output with the view switched to JSON. Set `LANGSMITH_TRACING=false` for eval runs.
- Tests: `tests/test_sufficiency.py` has 9 tests; the 5 `is_sufficient` tests pass; the 4 `check_sufficiency` tests are stale (they call `.wrap_tool_call`) and must be rewritten for `before_model` (fake `state` with messages, call `check_sufficiency.before_model(state, None)`). Full suite before the rewrite: 100 collected.

**Open items for 8a to close**
1. Rewrite the 4 `check_sufficiency` tests.
2. Confirm the same-id message replacement leaves no duplicate tool messages in the final state (print the message list in the notebook).
3. Ruff on `agent.py` / `sufficiency.py`: duplicate imports and unused names (`SUFFICIENCY_MODEL`, `ToolMessage` if unused); user decides on `--fix`.
4. `AGENT_MODEL` in the trace is `qwen/qwen3.6-flash` (the entry 2 candidate), not the GLM baseline: confirm that is intended before 8c.
5. Write entry 5 (8a: parallel-search finding, fix, live checks) in the experiments doc, draft first, user approves.

**Remaining steps**
- **8b** read `additional_kwargs["sufficiency"]` into the e2e rows in `eval/evaluation.py` (per search tool message; skip `status == "error"` messages; the tag is per step, so parallel searches of one step share it; no tag means fail-open). Compare with the judge's `correct` flag.
- **8c** failing set at least twice: cross-doc + date questions + the 6 refusal questions (`ns_refusal_1..6`). Compare `evidence_recall`, `raw_query_recall`, searches per question, latency, false refusals; list verdict-vs-judge disagreements for hand review; log in the experiments doc.
- **8d** model comparison `z-ai/glm-5.3-flash` vs `qwen/qwen3.6-flash`, same set, same runs, only the agent model changes; log cost + latency; closes entry 2.
- **8e** quote audit, then one full e2e (agent + judge) in tmux (~$0.35-0.50, 1.5-3 h). Faithfulness: decide offline scoring (`--eval faithfulness --run <file>`, store `contexts` only) before this run; pin `deepeval` (`==`).
- Note: `ns_perm_deny_6` (persona-denied, not in the 100-question e2e runs) was answered with a figure via `answer_from_tables` with 0 KB searches; Jev is not involved; cause (SQL) not investigated; personas are deferred.

## Gold data (fixed, don't change without being asked)
Edited 2026-10-14/15 at the user's request: `ns_date_2`, `ns_crossdoc_11`, `ns_crossdoc_7` (see Status above).
110 questions. `ns_fact_11` deleted; `ns_crossdoc_9` single-doc (doc_106) and `single_doc_factoid`; `ns_crosssource_6` and `_1` corrected; `ns_perm_allow_4` is `single_doc_factoid`; `table_lookup` means spreadsheet tables only. Personas deferred.
