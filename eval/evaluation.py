"""Retrieval evaluation metrics for single-doc factoid questions."""

import argparse
import json
import logging
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean

import dotenv

dotenv.load_dotenv()

import uuid

from ai_learning_project.config import (
    AGENT_MODEL,
    EMBEDDING_MODEL_NAME,
    EXCEL_TOOL_MODEL,
    RERANK_MODEL_NAME,
)
from ai_learning_project.retrieval.retriever import retrieve

logger = logging.getLogger(__name__)


def norm(s):
    return re.sub(r"\W+", " ", s.lower()).strip()


def token_overlap(golden_quote, text, threshold=0.9):
    # most/all gold words present, regardless of exact phrasing (docling's table
    # serialization rewords cells, e.g. "Detail = iOS 15+" instead of "|iOS 15+")
    gold_words = set(golden_quote.split())
    text_words = set(text.split())
    return len(gold_words & text_words) / len(gold_words) >= threshold


def is_gold(texts, golden_quote):
    # single chunk contains it, or it's split across two adjacent-by-rank chunks
    return any(token_overlap(golden_quote, t) for t in texts) or any(
        token_overlap(golden_quote, texts[i] + " " + texts[i + 1])
        for i in range(len(texts) - 1)
    )


def first_gold_rank(texts, golden_quote):
    for i, t in enumerate(texts, start=1):
        if token_overlap(golden_quote, t):
            return i
    for i in range(len(texts) - 1):
        if token_overlap(golden_quote, texts[i] + " " + texts[i + 1]):
            return (
                i + 2
            )  # rank where the second half (and full quote) becomes available
    return None


def gold_ranks(texts, quotes):
    return [first_gold_rank(texts, q) for q in quotes]


def recall_at_k(all_ranks, k):
    return mean(
        sum(r is not None and r <= k for r in ranks) / len(ranks) for ranks in all_ranks
    )


def complete_at_k(all_ranks, k):
    return mean(all(r is not None and r <= k for r in ranks) for ranks in all_ranks)


def mrr(all_ranks):
    return mean(
        1 / min(r for r in ranks if r) if any(ranks) else 0 for ranks in all_ranks
    )


def k_needed(ranks):
    return max(ranks) if None not in ranks else None


def is_full_hit(texts, golden_quote):
    # whole quote in one chunk, or both halves present anywhere in the retrieved set
    return any(token_overlap(golden_quote, t) for t in texts) or any(
        token_overlap(golden_quote, texts[i] + " " + texts[j])
        for i in range(len(texts))
        for j in range(len(texts))
        if i != j
    )


def _retrieve_all(questions, max_k):
    """Retrieve once per question at max_k. Each entry holds the full ranked
    texts; slice to a smaller k with _sliced(entries, k)."""
    entries = []
    for question in questions:
        quotes = [norm(e["quote"]) for e in question["gold_evidence"]]
        points = retrieve(question["question"], limit=max_k)
        entries.append((quotes, [norm(p.payload["content"]) for p in points]))
    return entries


def _sliced(entries, k):
    return [(q, texts[:k]) for q, texts in entries]


def hit_at_k(entries, k=5):
    hits = [is_gold(texts, q) for q, texts in _sliced(entries, k)]
    return sum(hits) / len(hits)


def full_hit_at_k(entries, k=5):
    hits = [is_full_hit(texts, q) for q, texts in _sliced(entries, k)]
    return sum(hits) / len(hits)


def evaluate_kb_questions(
    questions: list[dict], notes: str, label: str, k_values=(5, 10, 20)
) -> dict:
    missing = [q["qa_id"] for q in questions if not q.get("gold_evidence")]
    if missing:
        raise ValueError(f"questions without gold_evidence: {missing}")

    entries = _retrieve_all(questions, max_k=max(k_values))
    all_ranks = [gold_ranks(texts, quotes) for quotes, texts in entries]

    per_question = [
        {
            "qa_id": q["qa_id"],
            "question_type": q["question_type"],
            "gold_ranks": ranks,
            "k_needed": k_needed(ranks),
        }
        for q, ranks in zip(questions, all_ranks)
    ]

    return {
        "question_type": label,
        "notes": notes,
        "embedding_model": EMBEDDING_MODEL_NAME,
        "rerank_model": RERANK_MODEL_NAME,
        "question_count": len(questions),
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


def covers(tables, gold_tables):
    # every gold table is in `tables`
    return all(g in tables for g in gold_tables)


def evaluate_table_questions(questions: list[dict], notes: str) -> dict:
    # imported here so the kb eval doesn't load DuckDB and the SQL agent
    from ai_learning_project.tools.excel import answer_from_tables, con

    missing = [q["qa_id"] for q in questions if not q.get("gold_tables")]
    if missing:
        raise ValueError(f"questions without gold_tables: {missing}")

    all_tables = [t for (t,) in con.execute("SHOW TABLES").fetchall()]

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
                {**record, "error": repr(e), "table_hit": False, "used_hit": False}
            )
            continue

        retrieved = [
            t.removeprefix("Table ").split("\n")[0] for t in artifact["tables"]
        ]
        sql = " ".join(artifact["sql_queries"])
        used = [t for t in all_tables if t in sql]

        per_question.append(
            {
                **record,
                "answer": answer,
                "retrieved_tables": retrieved,
                "used_tables": used,
                "sql_queries": artifact["sql_queries"],
                "tool_results": artifact["tool_results"],
                "table_hit": covers(retrieved, gold_tables),
                "used_hit": covers(used, gold_tables),
            }
        )

    n = len(per_question)
    return {
        "question_type": "table_lookup",
        "notes": notes,
        "tool_model": EXCEL_TOOL_MODEL,
        "question_count": n,
        "metrics": {
            m: sum(bool(r.get(m)) for r in per_question) / n
            for m in ("table_hit", "used_hit")
        },
        "per_question": per_question,
    }


def rate(rows, metric):
    return sum(r[metric] for r in rows) / len(rows)


def evaluate_agent_routing(questions: list[dict], notes: str) -> dict:
    # imported here so the kb and excel evals don't build the agent
    from ai_learning_project.agent import agent

    per_question = []
    for q in questions:
        expected = set(q["expected_tools"])
        record = {"qa_id": q["qa_id"], "expected_tools": q["expected_tools"]}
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
                }
            )
            continue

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
                "exact_match": expected == called,
                "all_expected_called": expected <= called,
            }
        )

    metric_names = ("exact_match", "all_expected_called")

    groups = {}
    for r in per_question:
        label = " + ".join(sorted(r["expected_tools"]))
        groups.setdefault(label, []).append(r)

    return {
        "question_type": "agent_routing",
        "notes": notes,
        "agent_model": AGENT_MODEL,
        "question_count": len(per_question),
        "metrics": {
            "overall": {m: rate(per_question, m) for m in metric_names},
            "by_expected_tools": {
                g: {"count": len(rows), **{m: rate(rows, m) for m in metric_names}}
                for g, rows in groups.items()
            },
        },
        "per_question": per_question,
    }


REFUSAL = "i could not find this in the indexed documents"


def answer_status(text):
    return "abstained" if REFUSAL in text.lower() else "answered"


def evaluate_abstention(questions: list[dict], notes: str) -> dict:
    from ai_learning_project.agent import agent

    per_question = []
    for q in questions:
        record = {"qa_id": q["qa_id"], "answerable": bool(q["expected_tools"])}
        try:
            result = agent.invoke(
                {"messages": [{"role": "user", "content": q["question"]}]},
                config={"configurable": {"thread_id": str(uuid.uuid4())}},
            )
        except Exception as e:
            logger.exception("Agent failed on %s", q["qa_id"])
            per_question.append({**record, "error": repr(e), "status": "error"})
            continue

        text = result["messages"][-1].content
        per_question.append(
            {**record, "final_answer": text, "status": answer_status(text)}
        )

    return {
        "question_type": "abstention",
        "notes": notes,
        "agent_model": AGENT_MODEL,
        "question_count": len(per_question),
        "metrics": {
            "answerable": dict(
                Counter(r["status"] for r in per_question if r["answerable"])
            ),
            "unanswerable": dict(
                Counter(r["status"] for r in per_question if not r["answerable"])
            ),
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
        choices=["kb", "kb-multi", "excel", "agent", "abstain"],
        default="kb",
        help="Which evaluation to run.",
    )

    args = parser.parse_args()

    eval_path = Path(__file__).parent / "northstar_gold_questions.json"
    with eval_path.open("r", encoding="utf-8") as f:
        eval_data = json.load(f)

    questions = eval_data["questions"]

    if args.eval == "excel":
        table_questions = [
            q
            for q in questions
            if q["question_type"] == "table_lookup"
            and q.get("expected_tools") == ["answer_from_tables"]
        ]
        eval_results = evaluate_table_questions(table_questions, args.notes)

    elif args.eval == "agent":
        routing_questions = [q for q in questions if q.get("expected_tools")]
        eval_results = evaluate_agent_routing(routing_questions, args.notes)

    elif args.eval == "abstain":
        unanswerable = [
            q
            for q in questions
            if q["question_type"] == "unanswerable" and q["expected_access"] == "n/a"
        ]
        answerable = [q for q in questions if q.get("expected_tools")][::5]
        eval_results = evaluate_abstention(unanswerable + answerable, args.notes)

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

    runs_dir = Path(__file__).parent / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    save_path = runs_dir / f"{timestamp}.json"

    with save_path.open("w", encoding="utf-8") as f:
        json.dump(eval_results, f, indent=2, ensure_ascii=False)

    logger.info("Saved eval run to %s", save_path)


if __name__ == "__main__":
    main()
