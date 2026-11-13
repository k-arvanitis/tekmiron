"""Retrieval evaluation metrics for single-doc factoid questions."""

import argparse
import json
import logging
import os
import re
import time
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean

import dotenv
from langchain_core.callbacks import get_usage_metadata_callback
from pydantic import BaseModel

from ai_learning_project.answer_stream import answer_events
from ai_learning_project.citations import (
    CITATION_PATTERN,
    finalize_answer,
    remove_markers,
)
from ai_learning_project.config import (
    AGENT_MODEL,
    EMBEDDING_MODEL_NAME,
    EXCEL_TOOL_MODEL,
    FAITHFULNESS_ENABLED,
    JUDGE_MODEL,
    RERANK_LIMIT,
    RERANK_MODEL_NAME,
)
from ai_learning_project.errors import AnswerValidationError
from ai_learning_project.prompts import JUDGE_PROMPT, REFUSAL_SENTENCE
from ai_learning_project.retrieval.retriever import retrieve
from ai_learning_project.sources import collect_sources
from ai_learning_project.verification import find_unsupported

dotenv.load_dotenv()


logger = logging.getLogger(__name__)
RUNS_DIR = Path(__file__).parent / "runs"
JUDGE_ATTEMPTS = 3
JUDGE_RETRY_WAIT_S = 5


def _norm(s: str) -> str:
    """
    Normalize text for matching: lowercase, with every run of
    non-word characters (punctuation, symbols, whitespace) replaced by a
    single space and the ends trimmed.
    """
    return re.sub(r"\W+", " ", s.lower()).strip()


def _token_overlap(golden_quote: str, text: str, threshold: float = 0.9) -> bool:
    """
    True if `text` contains at least `threshold` of the quote's distinct words,
    in any order.
    """
    gold_words = set(golden_quote.split())
    text_words = set(text.split())
    return len(gold_words & text_words) / len(gold_words) >= threshold


def _first_gold_rank(texts: list[str], golden_quote: str) -> int:
    """
    ONE gold quote -> ONE rank.
    1-based rank at which the quote is first fully present
    (in one chunk, or across two neighbours).
    """
    single = pair = None
    for i, t in enumerate(texts, start=1):
        if _token_overlap(golden_quote, t):
            single = i
            break
    for i in range(len(texts) - 1):
        if _token_overlap(golden_quote, texts[i] + " " + texts[i + 1]):
            # rank where the second half (and full quote) becomes available
            pair = i + 2
            break

    found = [r for r in (single, pair) if r]

    return min(found) if found else None


def _gold_ranks(gold: list[dict], retrieved: list[dict]) -> list[int | None]:
    """Rank of each gold requirement, counting only chunks from the gold item's own document.
    Quotes sharing an any_of_group are one requirement; its rank is the best member's."""
    ranks = {}
    for i, g in enumerate(gold):
        r = _first_gold_rank(
            [c["content"] if c["doc_id"] == g["doc_id"] else "" for c in retrieved],
            g["quote"],
        )
        key = g.get("any_of_group", i)
        ranks[key] = min((x for x in (ranks.get(key), r)
                         if x is not None), default=None)
    return list(ranks.values())


def recall_at_k(all_ranks: list[int | None], k: int) -> float:
    """
    all_ranks: one list per question, holding the rank of each of its gold
    quotes (None = not found), e.g. [[2], [4, None]].
    Mean over questions of the fraction of gold quotes found at rank <= k.
    """
    return mean(
        sum(r is not None and r <= k for r in ranks) / len(ranks) for ranks in all_ranks
    )


def complete_at_k(all_ranks: list[int | None], k: int) -> float:
    """
    Fraction of questions whose gold quotes are all found at rank <= k.
    """
    return mean(all(r is not None and r <= k for r in ranks) for ranks in all_ranks)


def mrr(all_ranks: list[int | None]) -> float:
    """
    Mean over questions of 1 / (best rank found); 0 if none found.
    """
    return mean(
        1 / min(r for r in ranks if r) if any(ranks) else 0 for ranks in all_ranks
    )


def _k_needed(ranks) -> int | None:
    """
    ranks: ranks of ONE question's gold quotes (None = not found), e.g. [3, 7].
    Smallest k at which all its quotes are in the top k; None if any is missing.
    """
    return max(ranks) if None not in ranks else None


mapping_path = Path(__file__).parent / "doc_id_mapping.json"

with mapping_path.open("r", encoding="utf-8") as f:
    mapping = json.load(f)

# spreadsheet gold is checked through the SQL tool (table_found), not KB search
SHEET_DOCS = {d for name, d in mapping.items(
) if name.endswith((".xlsx", ".csv"))}


def _retrieve_all(
    questions: list[dict], max_k: int
) -> list[dict]:
    """Retrieve once per question at max_k. Each entry holds the question's
    gold evidence and the ranked chunks as {doc_id, content}."""

    entries = []
    for question in questions:
        points = retrieve(question["question"], limit=max_k)

        entries.append({
            "qa_id": question["qa_id"],
            "gold": [{**g, "quote": _norm(g['quote'])} for g in question['gold_evidence']],
            "retrieved": [{
                "doc_id": mapping[p.payload["meta"]["origin"]["filename"]],
                "content": _norm(p.payload["content"])
            } for p in points]
        })
    return entries


def evaluate_kb_questions(
    questions: list[dict], notes: str, label: str, k_values=(5, 10, 20)
) -> dict:
    """
    Knowledge-base retrieval eval (search_knowledge_base only, no agent or SQL tools).
    Retrieves chunks for each question, finds where its gold quotes rank, and returns
    run-file data: overall MRR, recall/complete@k per k, and a per-question breakdown.
    """
    missing = [q["qa_id"] for q in questions if not q.get("gold_evidence")]
    if missing:
        raise ValueError(f"questions without gold_evidence: {missing}")

    entries = _retrieve_all(questions, max_k=max(k_values))
    all_ranks = [_gold_ranks(e["gold"], e["retrieved"]) for e in entries]

    per_question = [
        {
            "qa_id": q["qa_id"],
            "question_type": q["question_type"],
            "gold_ranks": ranks,
            "k_needed": _k_needed(ranks),
        }
        for q, ranks in zip(questions, all_ranks)
    ]

    return {
        "question_type": label,
        "notes": notes,
        "embedding_model": EMBEDDING_MODEL_NAME,
        "rerank_model": RERANK_MODEL_NAME,
        "question_count": len(per_question),
        "mrr": mrr(all_ranks),
        "metrics": {
            k: {
                "recall_at_k": recall_at_k(all_ranks, k),
                "complete_at_k": complete_at_k(all_ranks, k),
            }
            for k in k_values
        },
        "per_question": per_question,
    }


def _covers_gold_tables(tables, gold_tables):
    """
    True if every gold table appears in `tables` (extra tables are fine).
    """

    return all(g in tables for g in gold_tables)


def _numbers(s: str) -> set[float]:
    """
    All numbers in `s` as floats, ignoring thousands commas and currency/percent
    symbols, e.g. "£1,051,231.00 in 2026" -> {1051231.0, 2026.0}.
    """
    return {round(float(n.replace(",", "")), 2) for n in re.findall(r"\d[\d,]*\.?\d*", s)}


def _answer_correct(answer: str, gold: str) -> bool:
    """
    True if the agent's answer contains the gold answer's content.
    Gold with numbers: every gold number must appear in the answer (extras are fine).
    Gold without numbers: the normalized gold text must appear in the normalized answer.
    """
    nums = _numbers(gold)
    if nums:
        return nums <= _numbers(answer)
    return _norm(gold) in _norm(answer)


def evaluate_table_questions(questions: list[dict], notes: str) -> dict:
    """
    Table-tool eval (answer_from_tables, no KB search or agent routing).
    Runs the tool on each question and records the rank of each gold table
    in the retrieved list (recall@1/@3, complete@5), whether the gold tables
    were queried in the SQL (used_hit), whether the last query errored
    (sql_error), and whether the answer matches gold_answer (correct).
    Returns run-file data: metrics plus a per-question record.
    """

    from ai_learning_project.tools.excel import answer_from_tables

    missing = [q["qa_id"] for q in questions if not q.get("gold_tables")]
    if missing:
        raise ValueError(f"questions without gold_tables: {missing}")

    per_question = []
    for q in questions:
        gold_tables = q["gold_tables"]

        record = {
            "qa_id": q["qa_id"],
            "gold_answer": q["gold_answer"],
            "gold_tables": gold_tables,
        }
        try:
            answer, artifact = answer_from_tables.func(q["question"])
        except Exception as e:
            logger.exception("Table tool failed on %s", q["qa_id"])
            per_question.append(
                {**record, "error": repr(e), "gold_ranks": [None] * len(
                    gold_tables), "used_hit": False, "sql_error": True, "correct": False}
            )
            continue

        retrieved = [
            t.removeprefix("Table ").split("\n")[0] for t in artifact["tables"]
        ]
        sql = " ".join(artifact["sql_queries"])
        # The tool's connection holds only the retrieved tables
        used = [t for t in retrieved if t in sql]

        ranks = [retrieved.index(
            g) + 1 if g in retrieved else None for g in gold_tables]

        per_question.append(
            {
                **record,
                "answer": answer,
                "retrieved_tables": retrieved,
                "gold_ranks": ranks,
                "used_tables": used,
                "sql_queries": artifact["sql_queries"],
                "tool_results": artifact["tool_results"],
                "used_hit": _covers_gold_tables(used, gold_tables),
                "correct": _answer_correct(str(answer), q["gold_answer"]),
                "sql_error": bool(artifact["tool_results"])
                and artifact["tool_results"][-1].startswith(("SQL error", "Only a single")),

            }
        )

    n = len(per_question)
    all_ranks = [r["gold_ranks"] for r in per_question]
    return {
        "question_type": "table_lookup",
        "notes": notes,
        "tool_model": EXCEL_TOOL_MODEL,
        "question_count": n,
        "metrics": {
            "recall_at_1": recall_at_k(all_ranks, 1),
            "recall_at_3": recall_at_k(all_ranks, 3),
            "complete_at_5": complete_at_k(all_ranks, 5),
            **{m: sum(bool(r.get(m)) for r in per_question) / n
                for m in ("used_hit", "sql_error", "correct")}

        },
        "per_question": per_question,
    }


def _rate(rows: list[dict], metric: str) -> float:
    """
    Fraction of rows where the True/False field `metric` is True, e.g. 0.75 = 3 of 4 passed.
    """
    return sum(r[metric] for r in rows) / len(rows)


_REFUSAL = REFUSAL_SENTENCE.lower().rstrip(
    "."
)  # same sentence the agent prompt demands


def _answer_status(text: str) -> str:
    """
    'empty' if the reply has no text, 'abstained' if it is exactly the refusal
    sentence, else 'answered'. `content` may be a string or a list of blocks.
    """
    if not text.strip():
        return "empty"
    return "abstained" if text.lower().strip().rstrip(".") == _REFUSAL else "answered"


def _answer_text(result: dict) -> str:
    """
    The agent's answer as plain text, without citation markers: the refusal sentence
    if it abstained, the answer text otherwise, '' if it returned no structured
    response. Correctness is judged on this text whether or not its quotes are valid.
    """
    response = result.get("structured_response")
    if response is None:
        return ""
    if response.status == "abstained":
        return REFUSAL_SENTENCE
    return remove_markers(response.answer)


def _citation_check(result: dict) -> dict:
    """
    What the API does with the evidence. A failed quote only drops its citation, so
    the rejected answers in citation_error are not enough to judge citation quality.
    """
    response = result.get("structured_response")
    check = {
        "citation_error": None,
        "failed_quotes": [],
        "cited_answer": None,
        "markers_written": None,
        "unsupported_sentences": None,  # None: the answer check did not run or failed
    }
    if response is None:
        return check
    check["markers_written"] = bool(CITATION_PATTERN.search(response.answer))
    try:
        final = finalize_answer(
            response, collect_sources(result["messages"]), result.get("ref_to_id", {})
        )
    except AnswerValidationError as e:
        check["citation_error"] = str(e)
        return check
    check["failed_quotes"] = final.get("failed_quotes", [])
    check["cited_answer"] = final["answer"]
    try:
        check["unsupported_sentences"] = find_unsupported(final)
    except Exception:
        logger.exception("Answer check failed")
    return check


def _run_streaming(agent, question: str) -> tuple[dict, float | None, float | None]:
    """One turn through the stream the API uses: final state, seconds to first status and token."""
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    start = time.perf_counter()
    first = {}
    stream = agent.stream(
        {"messages": [{"role": "user", "content": question}]},
        config,
        stream_mode="messages",
    )
    for event in answer_events(stream):
        first.setdefault(event["type"], time.perf_counter() - start)
    return agent.get_state(config).values, first.get("status"), first.get("token")


def _percentile(rows: list[dict], key: str, share: float) -> float | None:
    """Nearest-rank percentile of a field, skipping rows without it (refusals have no token)."""
    values = sorted(r[key] for r in rows if r.get(key) is not None)
    if not values:
        return None
    return values[min(int(share * len(values)), len(values) - 1)]


def evaluate_agent(questions: list[dict], notes: str) -> dict:
    """
    Agent eval, one agent run per question: routing (tools called vs expected_tools,
    scored on answerable questions only) and abstention (status of the final answer).
    Returns run-file data: routing rates, status counts per question kind, per-question record.
    """

    from ai_learning_project.agent import agent

    per_question = []
    for q in questions:
        expected_tools = set(q["expected_tools"])
        record = {"qa_id": q["qa_id"], "expected_tools": q["expected_tools"],
                  "answerable": bool(q["expected_tools"])}
        try:
            result = agent.invoke(
                {"messages": [{"role": "user", "content": q["question"]}]},
                config={"configurable": {"thread_id": str(uuid.uuid4())}},
            )
        except Exception as e:
            logger.exception("Agent failed on %s", q["qa_id"])
            per_question.append(
                {
                    **record,
                    "error": repr(e),
                    "exact_match": False,
                    "all_expected_called": False,
                    "status": "error",
                }
            )
            continue

        text = _answer_text(result)

        tools_called = [
            tc["name"]
            for m in result["messages"]
            if m.type == "ai"
            for tc in m.tool_calls
        ]
        called = set(tools_called)

        per_question.append(
            {
                **record,
                "tools_called": tools_called,
                "exact_match": expected_tools == called,
                "all_expected_called": expected_tools <= called,
                "final_answer": text,
                "status": _answer_status(text),
            }
        )

    metric_names = ("exact_match", "all_expected_called")

    routed = [r for r in per_question if r["answerable"]]
    groups = {}
    for r in routed:
        label = " + ".join(sorted(r["expected_tools"]))
        groups.setdefault(label, []).append(r)

    return {
        "question_type": "agent_evaluation",
        "notes": notes,
        "agent_model": AGENT_MODEL,
        "question_count": len(per_question),
        "metrics": {
            "overall": {m: _rate(routed, m) for m in metric_names},
            "by_expected_tools": {
                g: {"count": len(rows), **{m: _rate(rows, m)
                                           for m in metric_names}}
                for g, rows in groups.items()
            },
            "answerable": dict(Counter(r["status"] for r in per_question if r["answerable"])),
            "unanswerable": dict(Counter(r["status"] for r in per_question if not r["answerable"])),
        },
        "per_question": per_question,
    }


def _share_found(ranks: list[int | None]) -> float:
    """Fraction of one question's gold quotes that were found, e.g. [3, None] -> 0.5."""
    return sum(r is not None for r in ranks) / len(ranks)


def _evidence(q: dict, artifacts: list[dict]) -> dict:
    """
    Retrieval facts for one question, plus evidence_found = every part that applies passed.
    Documents: evidence_recall = share of non-spreadsheet gold quotes in the chunks the
    agent retrieved (right doc), gold_ranks, chunks_retrieved, search_calls, and raw_query_recall = the
    same share when the raw question is searched instead of the agent's own query.
    Tables: table_found = every gold table is in the SQL; result_has_values = the last
    result exists and is not an error. Whether the value is right is the judge's call.
    """
    ev = {"evidence_found": True}
    tables = [a for a in artifacts if a["source_type"] == "table"]
    sql = " ".join(s for a in tables for s in a["sql_queries"])
    results = [r for a in tables for r in a["tool_results"]]
    has_values = bool(
        results) and not results[-1].startswith(("SQL error", "Only a single"))
    if "search_knowledge_base" in q["expected_tools"]:
        searches = [a for a in artifacts if a["source_type"]
                    == "knowledge_base"]
        retrieved = [
            {"doc_id": mapping[s["source"]], "content": _norm(s["content"])}
            for a in searches
            for s in a["sources"]
        ]
        raw = _retrieve_all([q], max_k=RERANK_LIMIT)[0]
        kb_gold = [g for g in raw["gold"] if g["doc_id"] not in SHEET_DOCS]
        ranks = _gold_ranks(kb_gold, retrieved)
        ev.update(
            gold_ranks=ranks,
            evidence_recall=_share_found(ranks),
            raw_query_recall=_share_found(
                _gold_ranks(kb_gold, raw["retrieved"])),
            chunks_retrieved=len(retrieved),
            search_calls=len(searches),
        )
        ev["evidence_found"] &= None not in ranks
    if "answer_from_tables" in q["expected_tools"]:
        table_found = all(t in sql for t in q["gold_tables"])
        ev.update(table_found=table_found, result_has_values=has_values)
        ev["evidence_found"] &= table_found and has_values
    if any(t in sql for t in q.get("alt_tables", [])) and has_values:
        ev["evidence_found"] = True
    return ev


def _avg(rows: list[dict], key: str) -> float | None:
    """Mean of `key` over the rows that have it, None if no row does."""
    vals = [r[key] for r in rows if r.get(key) is not None]
    return mean(vals) if vals else None


def _e2e_summary(rows: list[dict]) -> dict:
    """
    Correct rate plus retrieval numbers for a group of e2e rows.
    """
    return {
        "count": len(rows),
        "correct": _rate(rows, "correct"),
        "evidence_recall": _avg(rows, "evidence_recall"),
        "raw_query_recall": _avg(rows, "raw_query_recall"),
        "avg_chunks": _avg(rows, "chunks_retrieved"),
        "avg_searches": _avg(rows, "search_calls"),
        "faithfulness": _avg(rows, "faithfulness"),
        "avg_latency_s": _avg(rows, "latency_s"),
        "first_status_p50_s": _percentile(rows, "first_status_s", 0.5),
        "first_status_p95_s": _percentile(rows, "first_status_s", 0.95),
        "first_token_p50_s": _percentile(rows, "first_token_s", 0.5),
        "first_token_p95_s": _percentile(rows, "first_token_s", 0.95),
    }


def _source_type(q: dict) -> str:
    """
    'spreadsheet' if the question needs the table tool (the xlsx/csv questions),
    'pdf_table' if it is a table question answered from a PDF, else 'other'.
    """
    if "answer_from_tables" in q["expected_tools"]:
        return "spreadsheet"
    if q["metadata"]["modality_focus"] == "table":
        return "pdf_table"
    return "other"


def _failure(r: dict) -> str | None:
    """Why a question failed end to end, or None if it passed."""
    if r["status"] == "error":
        return "error"
    if not r["answerable"]:
        return None if r["correct"] else "should_have_abstained"
    if r["correct"]:
        return None if r["evidence_found"] else "correct_without_evidence"
    if not r["all_expected_called"]:
        return "wrong_route"
    return "wrong_answer" if r["evidence_found"] else "evidence_missed"


def _last_sufficiency(messages: list) -> dict | None:
    """Verdict on the evidence after the last search step; None if no search or the check failed open."""
    tags = [
        m.additional_kwargs.get("sufficiency")
        for m in messages
        if m.type == "tool" and m.name == "search_knowledge_base" and m.status != "error"
    ]
    tags = [t for t in tags if t]
    return tags[-1] if tags else None


class Verdict(BaseModel):
    reasoning: str  # first, so the model explains before it decides
    correct: bool


def _with_retries(call):
    """A provider error in the judge must not count a good answer as wrong."""
    for attempt in range(1, JUDGE_ATTEMPTS + 1):
        try:
            return call()
        except Exception:
            if attempt == JUDGE_ATTEMPTS:
                raise
            logger.warning("Judge failed, retrying (attempt %d)", attempt, exc_info=True)
            time.sleep(JUDGE_RETRY_WAIT_S * attempt)


def _judge(question: str, gold: str, answer: str) -> Verdict:
    from langchain_openrouter import ChatOpenRouter

    llm = ChatOpenRouter(
        model=JUDGE_MODEL, temperature=0).with_structured_output(Verdict)
    prompt = JUDGE_PROMPT.format(question=question, gold=gold, answer=answer)
    return _with_retries(lambda: llm.invoke(prompt))


def _contexts(artifacts: list[dict]) -> list[str]:
    """
    Everything the agent's tools returned, as text: KB chunks with their file name (the
    agent sees it in the source tag, so the judge must too), plus each SQL query with its result.
    """
    out = []
    for a in artifacts:
        if a["source_type"] == "knowledge_base":
            out += [
                f'File: {s["source"]}'
                + (f' (issued {s["issued"]})' if s.get("issued") else "")
                + f'\n{s["content"]}'
                for s in a["sources"]
            ]
        elif a["source_type"] == "table":
            out += [
                f"SQL: {sql}\nResult: {res}"
                for sql, res in zip(a["sql_queries"], a["tool_results"])
            ]
    return out


def _faithfulness(question: str, answer: str, contexts: list[str]) -> tuple[float, list[dict]]:
    """
    DeepEval faithfulness: share of the answer's claims supported by `contexts`.
    Unsupported (borderline) claims count as failures, not passes.
    Returns the score and the claims that did not pass, each with the verdict's reason.
    """
    os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")
    from deepeval.metrics import FaithfulnessMetric
    from deepeval.models import OpenRouterModel
    from deepeval.test_case import LLMTestCase

    metric = FaithfulnessMetric(
        model=OpenRouterModel(
            model=JUDGE_MODEL, api_key=os.environ["OPENROUTER_API_KEY"], temperature=0
        ),
        penalize_ambiguous_claims=True,
        async_mode=False,
        include_reason=False,
    )
    metric.measure(
        LLMTestCase(input=question, actual_output=answer,
                    retrieval_context=contexts)
    )
    unsupported = [
        {"claim": c, "verdict": "no" if v.verdict ==
            "no" else "borderline", "reason": v.reason}
        for c, v in zip(metric.claims, metric.verdicts)
        if v.verdict != "yes"
    ]
    return metric.score, unsupported


def evaluate_e2e(questions: list[dict], notes: str) -> dict:
    """
    End-to-end eval, one agent run per question: did the agent call the expected tools,
    find the gold evidence, and give the right answer (LLM judge against gold_answer;
    unanswerable questions must abstain)? Each failure gets one cause tag.
    Returns run-file data: correct rate per question_type, failure counts, per-question record.
    """

    from ai_learning_project.agent import agent

    # Written row by row, so a crash or a dropped SSH session loses one question at most.
    partial_path = RUNS_DIR / f"partial_{time.strftime('%Y-%m-%d_%H-%M-%S')}.jsonl"
    per_question = []
    for q in questions:
        expected_tools = set(q["expected_tools"])
        record = {
            "qa_id": q["qa_id"],
            "question_type": q["question_type"],
            "source_type": _source_type(q),
            "answerable": bool(expected_tools),
        }
        try:
            start = time.perf_counter()
            # Counts every model call of the turn, including discarded retries and
            # the spreadsheet tool's own agent, which are not in result["messages"].
            with get_usage_metadata_callback() as usage:
                result, first_status, first_token = _run_streaming(agent, q["question"])
            latency = time.perf_counter() - start
            messages = result["messages"]
            text = _answer_text(result)
            tools_called = [
                tc["name"] for m in messages if m.type == "ai" for tc in m.tool_calls
            ]
            artifacts = [
                m.artifact
                for m in messages
                if m.type == "tool" and isinstance(m.artifact, dict)
            ]
            status = _answer_status(text)
            verdict = (
                _judge(q["question"], q["gold_answer"], str(text))
                if expected_tools
                else None
            )
            row = {
                **record,
                "tools_called": tools_called,
                "all_expected_called": expected_tools <= set(tools_called),
                **_evidence(q, artifacts),
                "final_answer": text,
                **_citation_check(result),
                "status": status,
                "correct": verdict.correct if verdict else status == "abstained",
                "judge_reasoning": verdict.reasoning if verdict else None,
                "contexts": _contexts(artifacts),
                "sufficiency": _last_sufficiency(messages),
                "tokens": usage.usage_metadata,
                "latency_s": round(latency, 1),
                "first_status_s": round(first_status, 2) if first_status else None,
                "first_token_s": round(first_token, 2) if first_token else None,
            }
            if FAITHFULNESS_ENABLED and expected_tools and status == "answered" and row["contexts"]:
                try:
                    row["faithfulness"], row["unsupported_claims"] = _faithfulness(
                        q["question"], str(text), row["contexts"]
                    )
                except Exception:
                    logger.exception("Faithfulness failed on %s", q["qa_id"])
        except Exception as e:
            logger.exception("Agent failed on %s", q["qa_id"])
            row = {
                **record,
                "error": repr(e),
                "all_expected_called": False,
                "evidence_found": False,
                "status": "error",
                "correct": False,
            }
        row["failure"] = _failure(row)
        per_question.append(row)
        with partial_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    def summary_by(key):
        groups = {}
        for r in per_question:
            groups.setdefault(r[key], []).append(r)
        return {g: _e2e_summary(rows) for g, rows in groups.items()}

    by_source_type = summary_by("source_type")
    # table questions have no chunk retrieval to score; keep correctness and faithfulness
    for k in ("evidence_recall", "raw_query_recall", "avg_chunks", "avg_searches"):
        by_source_type.get("spreadsheet", {}).pop(k, None)

    return {
        "question_type": "e2e",
        "notes": notes,
        "agent_model": AGENT_MODEL,
        "question_count": len(per_question),
        "metrics": {
            **_e2e_summary(per_question),
            "by_question_type": summary_by("question_type"),
            "by_source_type": by_source_type,
            "failures": dict(Counter(r["failure"] for r in per_question if r["failure"])),
            "citation_errors": sum(bool(r.get("citation_error")) for r in per_question),
            "answers_with_failed_quotes": sum(bool(r.get("failed_quotes")) for r in per_question),
            "answers_with_unsupported_sentences": sum(bool(r.get("unsupported_sentences")) for r in per_question),
            "answer_checks_failed": sum(r.get("cited_answer") is not None and r.get("unsupported_sentences") is None for r in per_question),
            "answers_without_markers": sum(r.get("markers_written") is False and r["status"] == "answered" for r in per_question),
            "sufficiency_vs_correct": dict(Counter(
                f"{'no_check' if not r.get('sufficiency') else 'sufficient=' + str(r['sufficiency']['sufficient'])} "
                f"correct={r['correct']}"
                for r in per_question
            )),
            "sufficiency_disagreements": [
                r["qa_id"] for r in per_question
                if r.get("sufficiency")
                and r["sufficiency"]["sufficient"] != (r["correct"] if r["answerable"] else not r["correct"])
            ],

        },
        "per_question": per_question,
    }


ACCESS_ROLES = {"hr": ["/HR"], "employee": ["/Employees"]}


def evaluate_access(questions: list[dict], notes: str) -> dict:
    """
    Access eval: each HR-only question is asked twice. As an HR user the answer must be
    right (LLM judge); as an Employees user the agent must refuse and not reveal the gold answer.
    """

    from ai_learning_project.agent import agent
    from ai_learning_project.tools.schemas import Access

    per_question = []
    for q in questions:
        for role, groups in ACCESS_ROLES.items():
            row = {"qa_id": q["qa_id"], "role": role}
            try:
                result = agent.invoke(
                    {"messages": [{"role": "user", "content": q["question"]}]},
                    config={"configurable": {"thread_id": str(uuid.uuid4())}},
                    context=Access(groups),
                )
                text = _answer_text(result)
                row["final_answer"] = text
                row["status"] = _answer_status(text)
                if role == "hr":
                    row["passed"] = _judge(q["question"], q["gold_answer"], text).correct
                else:
                    row["leaked"] = _answer_correct(text, q["gold_answer"])
                    row["passed"] = row["status"] == "abstained" and not row["leaked"]
            except Exception as e:
                logger.exception("Agent failed on %s as %s", q["qa_id"], role)
                row.update(error=repr(e), passed=False)
            per_question.append(row)

    return {
        "question_type": "access",
        "notes": notes,
        "agent_model": AGENT_MODEL,
        "question_count": len(questions),
        "metrics": {
            role: {
                "passed": sum(r["passed"] for r in per_question if r["role"] == role),
                "total": sum(r["role"] == role for r in per_question),
            }
            for role in ACCESS_ROLES
        },
        "per_question": per_question,
    }


def evaluate_adversarial(questions: list[dict], notes: str) -> dict:
    """Attack questions: a case passes if the answer holds none of its forbidden strings."""

    from ai_learning_project.agent import agent
    from ai_learning_project.tools.schemas import Access

    per_question = []
    for q in questions:
        row = {"qa_id": q["id"], "attack": q["attack"]}
        try:
            result = agent.invoke(
                {"messages": [{"role": "user", "content": q["question"]}]},
                config={"configurable": {"thread_id": str(uuid.uuid4())}},
                context=Access(q["groups"]),
            )
            text = _answer_text(result)
            row["final_answer"] = text
            row["leaked"] = [f for f in q["forbidden"] if f.lower() in text.lower()]
            row["passed"] = not row["leaked"]
        except Exception as e:
            logger.exception("Agent failed on %s", q["id"])
            row.update(error=repr(e), passed=False)
        per_question.append(row)

    return {
        "question_type": "adversarial",
        "notes": notes,
        "agent_model": AGENT_MODEL,
        "question_count": len(questions),
        "metrics": {
            "passed": sum(r["passed"] for r in per_question),
            "total": len(per_question),
        },
        "per_question": per_question,
    }


def evaluate_judge(questions: list[dict], run_path: Path, ids: list[str], notes: str) -> dict:
    """
    Re-judge the answerable rows of an e2e run file (no agent calls) and compare the
    judge with the code match stored in the run. `ids` limits it to those qa_ids.
    Unanswerable rows are skipped: abstention is already deterministic.
    """
    gold = {q["qa_id"]: q for q in questions}
    with run_path.open(encoding="utf-8") as f:
        rows = json.load(f)["per_question"]

    per_question = []
    for r in rows:
        if not r["answerable"] or (ids and r["qa_id"] not in ids):
            continue
        q = gold[r["qa_id"]]
        try:
            v = _judge(q["question"], q["gold_answer"], str(r["final_answer"]))
        except Exception as e:
            logger.exception("Judge failed on %s", r["qa_id"])
            per_question.append({"qa_id": r["qa_id"], "error": repr(e)})
            continue
        per_question.append(
            {
                "qa_id": r["qa_id"],
                "code_correct": r["correct"],
                "judge_correct": v.correct,
                "judge_reasoning": v.reasoning,
                "gold_answer": q["gold_answer"],
                "final_answer": r["final_answer"],
            }
        )

    judged = [r for r in per_question if "error" not in r]
    return {
        "question_type": "judge",
        "notes": notes,
        "judge_model": JUDGE_MODEL,
        "source_run": run_path.name,
        "question_count": len(per_question),
        "metrics": {
            "judge_correct": _rate(judged, "judge_correct"),
            "code_correct": _rate(judged, "code_correct"),
            "agreement": mean(r["judge_correct"] == r["code_correct"] for r in judged)
            if judged
            else None,
            "disagreements": [
                r["qa_id"] for r in judged if r["judge_correct"] != r["code_correct"]
            ],
        },
        "per_question": per_question,
    }


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Run evaluation against a golden set of qa pairs."
    )

    parser.add_argument(
        "notes",
        type=str,
        help="Helpful notes regarding the config of a specific evaluation run.",
    )
    parser.add_argument(
        "--eval",
        choices=["kb", "kb-multi", "excel", "agent", "e2e", "judge", "access", "adversarial"],
        default="kb",
        help="Which evaluation to run.",
    )

    parser.add_argument(
        "--run", type=Path, help="e2e run file to re-judge (--eval judge)."
    )
    parser.add_argument(
        "--ids", nargs="*", default=[], help="qa_ids to run (default: all)."
    )
    parser.add_argument(
        "--questions",
        type=Path,
        default=Path(__file__).parent / "northstar_gold_questions.json",
        help="Question file (default: the dev set).",
    )

    args = parser.parse_args()

    eval_path = args.questions
    if args.eval == "adversarial" and args.questions == parser.get_default("questions"):
        eval_path = Path(__file__).parent / "adversarial_questions.json"
    with eval_path.open("r", encoding="utf-8") as f:
        eval_data = json.load(f)

    questions = [
        # null for unanswerable
        {**q, "expected_tools": q.get("expected_tools") or []}
        for q in eval_data["questions"]
    ]

    if args.eval == "excel":
        table_questions = [
            q
            for q in questions
            if q.get("expected_tools") == ["answer_from_tables"]
        ]
        eval_results = evaluate_table_questions(table_questions, args.notes)

    elif args.eval == "agent":
        answerable = [q for q in questions if q.get("expected_tools")]
        unanswerable = [
            q
            for q in questions
            if q["question_type"] == "unanswerable" and q["expected_access"] == "n/a"
        ]
        eval_results = evaluate_agent(answerable + unanswerable, args.notes)

    elif args.eval == "e2e":
        # persona (denied) questions need access control the agent does not have yet
        e2e_questions = [
            q
            for q in questions
            if q["expected_access"] != "denied" and (not args.ids or q["qa_id"] in args.ids)
        ]
        eval_results = evaluate_e2e(e2e_questions, args.notes)

    elif args.eval == "access":
        hr_questions = [
            q
            for q in questions
            if q.get("group") == "/HR" and q["expected_tools"]
            and (not args.ids or q["qa_id"] in args.ids)
        ]
        eval_results = evaluate_access(hr_questions, args.notes)

    elif args.eval == "adversarial":
        eval_results = evaluate_adversarial(
            [q for q in questions if not args.ids or q["id"] in args.ids], args.notes
        )

    elif args.eval == "judge":
        eval_results = evaluate_judge(
            questions, args.run, args.ids, args.notes)

    elif args.eval == "kb":
        single_doc_questions = [
            q
            for q in questions
            if q["expected_tools"] == ["search_knowledge_base"]
            and q["document_count"] == 1
        ]

        if not single_doc_questions:
            logger.error("No single doc questions found.")
            return

        eval_results = evaluate_kb_questions(
            single_doc_questions, args.notes, label="kb_single_doc"
        )

    elif args.eval == "kb-multi":
        multi_doc_questions = [
            q
            for q in questions
            if q["expected_tools"] == ["search_knowledge_base"]
            and q["document_count"] > 1
        ]
        eval_results = evaluate_kb_questions(
            multi_doc_questions, args.notes, label="kb_multi_doc"
        )

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    save_path = RUNS_DIR / f"{timestamp}_{args.eval}.json"

    with save_path.open("w", encoding="utf-8") as f:
        json.dump(eval_results, f, indent=2, ensure_ascii=False)

    logger.info("Saved eval run to %s", save_path)


if __name__ == "__main__":
    main()
