# Evaluation plan

How to measure the whole system against `eval/northstar_gold_questions.json`.
Status: planned, nothing here is implemented yet except the existing evals in `eval/evaluation.py`.

## Principle

- Score each path with its own metrics: documents (recall@k, complete@k, MRR), tables (table recall, execution accuracy), routing (tool match), abstention.
- Never average metrics of different kinds into one number.
- Add one end-to-end "answer correct" check, the only thing every question type shares.
- Component metrics are for debugging. The end-to-end number is what gets reported.
- Multiplying component scores (0.9 x 0.9) is only an estimate: the evals use different inputs, failures are correlated, and the agent can recover (retry with the other tool).

## Tracks

| Track | Questions | Component metrics | End to end |
|---|---|---|---|
| Documents | `search_knowledge_base` | recall@k, complete@k, MRR on the raw question (`kb`, `kb-multi`) | answer correct; gold quote found in the chunks the agent actually retrieved (union over all its searches) |
| Tables | `answer_from_tables` | table recall@1/@3 by rank; execution accuracy (answer value vs `gold_answer`) | answer correct |
| Routing | all answerable | exact_match, all_expected_called, per tool group (`agent`) | n/a, it is a component |
| Abstention | unanswerable + sampled answerable | abstain rate, over-refusal rate (`abstain`) | abstained = correct for unanswerable |

## `--eval all` (first version: a wrapper)

Runs the five existing evals with the same question filters `main` uses, nests each result unchanged, adds a scorecard of headline numbers.

```python
{
    "question_type": "all",
    "notes": "...",
    "scorecard": {                      # numbers only, copied from "results"
        "kb_single_doc": {"recall@5": ..., "complete@5": ..., "mrr": ...},
        "kb_multi_doc":  {"recall@5": ..., "complete@5": ..., "mrr": ...},
        "table_lookup":  {"table_hit": ..., "used_hit": ...},
        "agent_routing": {"exact_match": ..., "all_expected_called": ...},
        "abstention":    {"answerable_answered": ..., "unanswerable_abstained": ...},
    },
    "results": {                        # full output of each eval, unchanged
        "kb": {...}, "kb_multi": {...}, "excel": {...}, "agent": {...}, "abstain": {...},
    },
}
```

Code changes:
1. Move the question filters out of `main`'s `if/elif` into small selector functions, shared by `--eval kb` and `--eval all`.
2. `_scorecard(results)`: reads headline numbers out of `results`; turns abstention counts into rates.
3. Save one file; put the eval name in the run file name.

Known limits of the wrapper: the agent runs twice (`agent` and `abstain`); no end-to-end answer check yet.

## Later: end-to-end layer

One agent pass per question that records, per question:
- tools called, routing ok;
- evidence found (gold quote in the union of retrieved chunks, matched to the right `doc_id`; for tables, gold table in the SQL with a non-error result);
- final answer, correct (code match for numbers/short strings, LLM judge otherwise, validated on 20-30 hand labels);
- status answered / abstained / error.

Failure cause per question: wrong route, evidence missed, evidence present but wrong answer, correct without evidence.
Note: the evidence check is stronger for documents (quote) than for tables (table in SQL), so lean on `correct` for table questions.

## Fix before trusting any number (from the audit)

Code:
1. KB matching ignores `doc_id` (wrong-document chunks count as hits).
2. `_first_gold_rank` returns the single-chunk rank even when a pair completes the quote earlier; take the minimum.
3. Table eval: `table_hit` is nearly always 1.0 (5 of 6 tables returned). Use rank-based table recall. Compare answers to `gold_answer`. Include the `numeric_reasoning` questions and `ns_crossdoc_8`.
4. Abstention: handle list/empty `content` (status `empty`).
5. Merge routing and abstention into one agent pass.

Gold data:
- `ns_crossdoc_9`: make single-doc (doc_106 only); doc_117 is not chunked.
- `ns_crosssource_6`: the doc_125 quote is in no chunk.
- `ns_crosssource_1`: "March 2026" hiring detail is not in the Q2 review.
- `ns_perm_allow_4` / `ns_perm_deny_4`: PDF question labeled as table.
- Duplicates: `ns_fact_11` = `ns_fact_2`, `ns_fact_16` ~ `ns_fact_3`.
- Persona is null on many questions that touch restricted documents.

## References

- Component vs end-to-end evaluation: [Confident AI](https://www.confident-ai.com/blog/llm-agent-evaluation-complete-guide), [neuralbase](https://theneuralbase.com/ragas/learn/intermediate/end-to-end-vs-component-evaluation/), [agent eval with RAGAS](https://theneuralbase.com/ragas/learn/advanced/agent-evaluation-with-ragas/)
- Text-and-table retrieval metrics: [T²-RAGBench](https://arxiv.org/pdf/2506.12071), [BM25 to Corrective RAG](https://arxiv.org/html/2604.01733v1)
- Table retrieval + execution accuracy: [TARGET](https://ir.cwi.nl/pub/34818/34818.pdf), [Ragas text-to-SQL](https://docs.ragas.io/en/stable/howtos/applications/text2sql/)
- Multimodal document RAG: [MMDocIR](https://arxiv.org/html/2501.08828v3), [UniDoc-Bench](https://arxiv.org/html/2510.03663v3)
- Retriever vs generator diagnostics: [RAGChecker](https://alphaxiv.org/abs/2408.08067)
