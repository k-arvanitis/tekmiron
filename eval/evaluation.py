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
from ai_learning_project.prompts import REFUSAL_SENTENCE
from ai_learning_project.retrieval.retriever import retrieve

logger = logging.getLogger(__name__)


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
    for i, t in enumerate(texts, start=1):
        if _token_overlap(golden_quote, t):
            return i
    for i in range(len(texts) - 1):
        if _token_overlap(golden_quote, texts[i] + " " + texts[i + 1]):
            return (
                i + 2
            )  # rank where the second half (and full quote) becomes available
    return None


def _gold_ranks(texts: list[str], golden_quotes: list[str]) -> list[int]:
    """
    ONE question (with one OR MORE gold quotes) -> a LIST of ranks.
    Rank of each gold quote in the retrieved chunks, in quote order (None if missing).
    """
    return [_first_gold_rank(texts, q) for q in golden_quotes]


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


def _retrieve_all(
    questions: list[str], max_k: int
) -> list[tuple[list[str], list[str]]]:
    """Retrieve once per question at max_k. Each entry holds the full ranked
    texts; slice to a smaller k with _sliced(entries, k)."""
    entries = []
    for question in questions:
        quotes = [_norm(e["quote"]) for e in question["gold_evidence"]]
        points = retrieve(question["question"], limit=max_k)
        entries.append((quotes, [_norm(p.payload["content"]) for p in points]))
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
    all_ranks = [_gold_ranks(texts, quotes) for quotes, texts in entries]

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


def evaluate_table_questions(questions: list[dict], notes: str) -> dict:
    """
    Table-tool eval (answer_from_tables, no KB search or agent routing).
    Runs the tool on each question and checks whether the gold tables were
    retrieved (table_hit) and actually queried in the SQL (used_hit).
    Returns run-file data: hit rates plus a per-question record.
    """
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
                "table_hit": _covers_gold_tables(retrieved, gold_tables),
                "used_hit": _covers_gold_tables(used, gold_tables),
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


def _rate(rows: list[dict], metric: str) -> float:
    """
    Fraction of rows where the True/False field `metric` is True, e.g. 0.75 = 3 of 4 passed.
    """
    return sum(r[metric] for r in rows) / len(rows)


def evaluate_agent_routing(questions: list[dict], notes: str) -> dict:
    """
    Agent routing eval: does the agent call the right tool(s) for each question?
    Runs the full agent per question, compares the tools it called with expected_tools,
    and returns run-file data: overall and per-tool-group rates, plus a per-question record.
    """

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
            "overall": {m: _rate(per_question, m) for m in metric_names},
            "by_expected_tools": {
                g: {"count": len(rows), **{m: _rate(rows, m) for m in metric_names}}
                for g, rows in groups.items()
            },
        },
        "per_question": per_question,
    }


_REFUSAL = REFUSAL_SENTENCE.lower().rstrip(
    "."
)  # same sentence the agent prompt demands


def _answer_status(text: str) -> str:
    """
    'abstained' if the agent's reply contains the refusal sentence, else 'answered'.
    """
    return "abstained" if _REFUSAL in text.lower() else "answered"


def evaluate_abstention(questions: list[dict], notes: str) -> dict:
    """
    Abstention eval: does the agent refuse unanswerable questions and answer answerable ones?
    Runs the full agent per question, labels each reply abstained/answered/error,
    and returns run-file data: status counts per question kind plus a per-question record.
    """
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
            {**record, "final_answer": text, "status": _answer_status(text)}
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
