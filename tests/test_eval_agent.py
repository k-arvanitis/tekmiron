import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain.messages import ToolMessage

from ai_learning_project.prompts import REFUSAL_SENTENCE
from ai_learning_project.schemas import AgentBlock, Evidence


@pytest.fixture
def ev(monkeypatch, tmp_path):
    """eval/evaluation.py with the retriever stubbed (it loads models on import)."""
    monkeypatch.setitem(
        sys.modules,
        "ai_learning_project.retrieval.retriever",
        SimpleNamespace(retrieve=lambda query, limit=10: []),
    )
    path = Path(__file__).parents[1] / "eval" / "evaluation.py"
    spec = importlib.util.spec_from_file_location("eval_evaluation", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "RUNS_DIR", tmp_path)
    return mod


@pytest.fixture(autouse=True)
def fake_answer_check(ev, monkeypatch):
    monkeypatch.setattr(ev, "find_unsupported", lambda final: [])


@pytest.fixture(autouse=True)
def fake_judge(ev, monkeypatch):
    """Stand-in for the LLM judge: the old code match."""
    monkeypatch.setattr(
        ev, "_judge", lambda q, gold, answer: ev.Verdict(reasoning="r", correct=ev._answer_correct(answer, gold))
    )
    monkeypatch.setattr(ev, "_faithfulness", lambda q, answer, contexts: (1.0, []))


def _structured(text, quote="q"):
    if text == REFUSAL_SENTENCE:
        return AgentBlock(status="abstained", answer="", evidence=[])
    return AgentBlock(
        status="answered",
        answer=f"{text} [[cite:S1]]",
        evidence=[Evidence(source_ref="S1", quote=quote)],
    )


def _reply(tools, text):
    ai = SimpleNamespace(type="ai", tool_calls=[{"name": t} for t in tools], content="")
    return {"messages": [ai], "structured_response": _structured(text)}


@pytest.fixture
def fake_agent(monkeypatch):
    """Fake agent: replies keyed by question text; an Exception value is raised."""
    replies = {}
    calls = []

    def invoke(payload, config):
        question = payload["messages"][0]["content"]
        calls.append(question)
        reply = replies[question]
        if isinstance(reply, Exception):
            raise reply
        return reply

    states = {}

    def stream(payload, config, stream_mode):
        states[config["configurable"]["thread_id"]] = invoke(payload, config)
        return fake_agent.chunks

    def get_state(config):
        return SimpleNamespace(values=states[config["configurable"]["thread_id"]])

    monkeypatch.setitem(
        sys.modules,
        "ai_learning_project.agent",
        SimpleNamespace(agent=SimpleNamespace(invoke=invoke, stream=stream, get_state=get_state)),
    )
    fake_agent.chunks = []
    fake_agent.replies = replies
    fake_agent.calls = calls
    return fake_agent


def _q(qa_id, tools):
    return {"qa_id": qa_id, "question": qa_id, "expected_tools": tools}


def test_one_invoke_per_question_records_routing_and_status(ev, fake_agent):
    fake_agent.replies.update(
        {
            "ok": _reply(["search_knowledge_base"], "The answer is 42."),
            "wrong": _reply(["answer_from_tables"], REFUSAL_SENTENCE),
            "unans": _reply([], REFUSAL_SENTENCE),
        }
    )
    qs = [_q("ok", ["search_knowledge_base"]), _q("wrong", ["search_knowledge_base"]), _q("unans", [])]

    out = ev.evaluate_agent(qs, "n")

    assert fake_agent.calls == ["ok", "wrong", "unans"]
    by_id = {r["qa_id"]: r for r in out["per_question"]}
    assert by_id["ok"]["exact_match"] and by_id["ok"]["status"] == "answered"
    assert not by_id["wrong"]["exact_match"] and by_id["wrong"]["status"] == "abstained"
    assert by_id["unans"]["status"] == "abstained"
    assert out["metrics"]["answerable"] == {"answered": 1, "abstained": 1}
    assert out["metrics"]["unanswerable"] == {"abstained": 1}


def test_routing_ignores_unanswerable_rows(ev, fake_agent):
    fake_agent.replies.update(
        {
            "ok": _reply(["search_knowledge_base"], "x"),
            "unans": _reply([], REFUSAL_SENTENCE),
        }
    )
    out = ev.evaluate_agent([_q("ok", ["search_knowledge_base"]), _q("unans", [])], "n")

    assert out["metrics"]["overall"] == {"exact_match": 1.0, "all_expected_called": 1.0}
    assert list(out["metrics"]["by_expected_tools"]) == ["search_knowledge_base"]


def test_agent_failure_is_recorded_not_raised(ev, fake_agent):
    fake_agent.replies.update(
        {"boom": RuntimeError("down"), "ok": _reply(["search_knowledge_base"], "x")}
    )
    qs = [_q("boom", ["search_knowledge_base"]), _q("ok", ["search_knowledge_base"])]

    out = ev.evaluate_agent(qs, "n")

    assert out["metrics"]["answerable"] == {"error": 1, "answered": 1}
    assert out["metrics"]["overall"]["exact_match"] == 0.5


def _e2e_reply(tools, text, *artifacts, sufficiency=None):
    ai = SimpleNamespace(type="ai", tool_calls=[{"name": t} for t in tools], content="")
    tool_msgs = [
        SimpleNamespace(
            type="tool",
            name="search_knowledge_base" if a["source_type"] == "knowledge_base" else "answer_from_tables",
            status="success",
            additional_kwargs={"sufficiency": sufficiency} if sufficiency else {},
            artifact=a,
        )
        for a in artifacts
    ]
    return {"messages": [ai, *tool_msgs], "structured_response": _structured(text)}


def _kb(content):
    return {
        "source_type": "knowledge_base",
        "sources": [{"source": "a.pdf", "content": content}],
    }


def _table(sql, result):
    return {"source_type": "table", "sql_queries": [sql], "tool_results": [result]}


def _doc_q(qa_id="d1"):
    return {
        **_q(qa_id, ["search_knowledge_base"]),
        "question_type": "single_doc_factoid",
        "metadata": {"modality_focus": "text"},
        "gold_answer": "Warsaw",
        "gold_evidence": [{"doc_id": "doc_1", "quote": "Office is in Warsaw"}],
    }


def _table_q():
    return {
        **_q("t1", ["answer_from_tables"]),
        "question_type": "table_lookup",
        "metadata": {"modality_focus": "table"},
        "gold_answer": "£1,200",
        "gold_tables": ["sales_summary"],
    }


@pytest.mark.parametrize(
    "reply, failure",
    [
        (_e2e_reply(["search_knowledge_base"], "Warsaw", _kb("The Office is in Warsaw")), None),
        (_e2e_reply(["search_knowledge_base"], "Paris", _kb("The Office is in Warsaw")), "wrong_answer"),
        (_e2e_reply(["search_knowledge_base"], "Paris", _kb("Nothing relevant")), "evidence_missed"),
        (_e2e_reply(["search_knowledge_base"], "Warsaw", _kb("Nothing relevant")), "correct_without_evidence"),
        (_e2e_reply([], "Paris"), "wrong_route"),
        (RuntimeError("down"), "error"),
    ],
)
def test_e2e_document_failure_tags(ev, fake_agent, monkeypatch, reply, failure):
    monkeypatch.setitem(ev.mapping, "a.pdf", "doc_1")
    fake_agent.replies["d1"] = reply

    out = ev.evaluate_e2e([_doc_q()], "n")

    assert out["per_question"][0]["failure"] == failure


def test_e2e_table_evidence_needs_gold_table_and_number(ev, fake_agent):
    good = _e2e_reply(
        ["answer_from_tables"], "It is £1,200", _table("SELECT * FROM sales_summary", "[(1200,)]")
    )
    wrong_table = _e2e_reply(
        ["answer_from_tables"], "It is £1,200", _table("SELECT * FROM other", "[(1200,)]")
    )
    for reply, failure in [(good, None), (wrong_table, "correct_without_evidence")]:
        fake_agent.replies["t1"] = reply
        assert ev.evaluate_e2e([_table_q()], "n")["per_question"][0]["failure"] == failure


def test_e2e_unanswerable_must_abstain(ev, fake_agent):
    q = {**_q("u1", []), "question_type": "unanswerable", "metadata": {"modality_focus": "unsupported"}}
    fake_agent.replies["u1"] = _e2e_reply([], REFUSAL_SENTENCE)
    assert ev.evaluate_e2e([q], "n")["per_question"][0]["failure"] is None

    fake_agent.replies["u1"] = _e2e_reply([], "Sure, it is 5.")
    out = ev.evaluate_e2e([q], "n")
    assert out["metrics"]["failures"] == {"should_have_abstained": 1}
    assert out["metrics"]["by_question_type"]["unanswerable"]["correct"] == 0.0


def test_e2e_missing_structured_response_is_an_empty_answer(ev, fake_agent):
    fake_agent.replies["d1"] = {"messages": [], "structured_response": None}

    row = ev.evaluate_e2e([_doc_q()], "n")["per_question"][0]

    assert (row["status"], row["correct"], row["failure"]) == ("empty", False, "wrong_route")


def test_e2e_records_citation_errors(ev, fake_agent, monkeypatch):
    monkeypatch.setitem(ev.mapping, "a.pdf", "doc_1")
    tool = ToolMessage(
        content="x",
        tool_call_id="1",
        name="search_knowledge_base",
        artifact={
            "source_type": "knowledge_base",
            "sources": [{"id": "c1", "source": "a.pdf", "content": "The Office is in Warsaw"}],
        },
    )
    ai = SimpleNamespace(type="ai", tool_calls=[{"name": "search_knowledge_base"}], content="")
    for quote, expected in [("Office is in Warsaw", None), ("Office is in Paris", "Quote does not match source: S1")]:
        fake_agent.replies["d1"] = {
            "messages": [ai, tool],
            "structured_response": _structured("Warsaw", quote),
            "ref_to_id": {"S1": "kb:c1"},
        }
        out = ev.evaluate_e2e([_doc_q()], "n")
        assert out["per_question"][0]["citation_error"] == expected
        assert out["metrics"]["citation_errors"] == (expected is not None)


def test_source_type(ev):
    pdf_table = {"expected_tools": ["search_knowledge_base"], "metadata": {"modality_focus": "table"}}
    assert ev._source_type(_table_q()) == "spreadsheet"
    assert ev._source_type(pdf_table) == "pdf_table"
    assert ev._source_type(_doc_q()) == "other"


def test_e2e_metrics_split_by_source_type(ev, fake_agent):
    fake_agent.replies["t1"] = _e2e_reply(
        ["answer_from_tables"], "It is £1,200", _table("SELECT * FROM sales_summary", "[(1200,)]")
    )
    fake_agent.replies["u1"] = _e2e_reply([], "Sure, it is 5.")
    u = {**_q("u1", []), "question_type": "unanswerable", "metadata": {"modality_focus": "unsupported"}}

    out = ev.evaluate_e2e([_table_q(), u], "n")

    by_source = out["metrics"]["by_source_type"]
    assert (by_source["spreadsheet"]["correct"], by_source["other"]["correct"]) == (1.0, 0.0)


def test_e2e_retrieval_metrics(ev, fake_agent, monkeypatch):
    monkeypatch.setitem(ev.mapping, "a.pdf", "doc_1")
    q = _doc_q()
    q["gold_evidence"].append({"doc_id": "doc_1", "quote": "Founded in 1999"})
    fake_agent.replies["d1"] = _e2e_reply(
        ["search_knowledge_base"], "Paris", _kb("The Office is in Warsaw"), _kb("Nothing")
    )

    out = ev.evaluate_e2e([q], "n")

    row = out["per_question"][0]
    assert (row["evidence_recall"], row["chunks_retrieved"], row["search_calls"]) == (0.5, 2, 2)
    assert row["raw_query_recall"] == 0.0  # stubbed retriever returns nothing
    assert out["metrics"]["evidence_recall"] == 0.5


def test_e2e_recall_skips_spreadsheet_gold(ev, fake_agent, monkeypatch):
    monkeypatch.setitem(ev.mapping, "a.pdf", "doc_1")
    monkeypatch.setattr(ev, "SHEET_DOCS", {"doc_9"})
    q = _doc_q()
    q["gold_evidence"].append({"doc_id": "doc_9", "quote": "Poland 290000 430000"})
    fake_agent.replies["d1"] = _e2e_reply(
        ["search_knowledge_base"], "Warsaw", _kb("The Office is in Warsaw")
    )

    row = ev.evaluate_e2e([q], "n")["per_question"][0]
    assert (row["evidence_recall"], row["evidence_found"]) == (1.0, True)


def test_e2e_table_found_vs_values(ev, fake_agent):
    fake_agent.replies["t1"] = _e2e_reply(
        ["answer_from_tables"], "x", _table("SELECT * FROM sales_summary", "SQL error: bad")
    )
    row = ev.evaluate_e2e([_table_q()], "n")["per_question"][0]
    assert (row["table_found"], row["result_has_values"]) == (True, False)


def test_e2e_correct_comes_from_judge(ev, fake_agent, monkeypatch):
    monkeypatch.setitem(ev.mapping, "a.pdf", "doc_1")
    calls = []

    def judge(q, gold, answer):
        calls.append(q)
        return ev.Verdict(reasoning="because", correct=True)

    monkeypatch.setattr(ev, "_judge", judge)
    u = {**_q("u1", []), "question_type": "unanswerable", "metadata": {"modality_focus": "unsupported"}}
    fake_agent.replies["d1"] = _e2e_reply(["search_knowledge_base"], "Paris", _kb("The Office is in Warsaw"))
    fake_agent.replies["u1"] = _e2e_reply([], REFUSAL_SENTENCE)

    rows = ev.evaluate_e2e([_doc_q(), u], "n")["per_question"]

    assert (rows[0]["correct"], rows[0]["judge_reasoning"]) == (True, "because")
    assert len(calls) == 1  # unanswerable rows skip the judge
    assert (rows[1]["correct"], rows[1]["judge_reasoning"]) == (True, None)


def test_e2e_contexts_and_faithfulness(ev, fake_agent, monkeypatch):
    monkeypatch.setitem(ev.mapping, "a.pdf", "doc_1")
    seen = []

    def faith(q, answer, contexts):
        seen.append(contexts)
        return 0.5, [{"claim": "c", "verdict": "borderline", "reason": "r"}]

    monkeypatch.setattr(ev, "_faithfulness", faith)
    fake_agent.replies["d1"] = _e2e_reply(["search_knowledge_base"], "Warsaw", _kb("The Office is in Warsaw"))
    fake_agent.replies["t1"] = _e2e_reply(
        ["answer_from_tables"], "It is £1,200", _table("SELECT * FROM sales_summary", "[(1200,)]")
    )

    out = ev.evaluate_e2e([_doc_q(), _table_q()], "n")

    doc, table = out["per_question"]
    assert doc["contexts"] == ["File: a.pdf\nThe Office is in Warsaw"]
    assert table["contexts"] == ["SQL: SELECT * FROM sales_summary\nResult: [(1200,)]"]
    assert (doc["faithfulness"], doc["unsupported_claims"][0]["verdict"]) == (0.5, "borderline")
    assert len(seen) == 2
    assert out["metrics"]["faithfulness"] == 0.5


def test_e2e_faithfulness_skips_refusals_and_survives_errors(ev, fake_agent, monkeypatch):
    monkeypatch.setitem(ev.mapping, "a.pdf", "doc_1")
    fake_agent.replies["d1"] = _e2e_reply(["search_knowledge_base"], REFUSAL_SENTENCE, _kb("x"))
    row = ev.evaluate_e2e([_doc_q()], "n")["per_question"][0]
    assert "faithfulness" not in row  # abstained: nothing to check

    def boom(q, answer, contexts):
        raise RuntimeError("judge down")

    monkeypatch.setattr(ev, "_faithfulness", boom)
    fake_agent.replies["d1"] = _e2e_reply(["search_knowledge_base"], "Warsaw", _kb("The Office is in Warsaw"))
    row = ev.evaluate_e2e([_doc_q()], "n")["per_question"][0]
    assert (row["status"], row["correct"], "faithfulness" in row) == ("answered", True, False)


def test_e2e_records_sufficiency_and_disagreements(ev, fake_agent, monkeypatch):
    monkeypatch.setitem(ev.mapping, "a.pdf", "doc_1")
    unans = {**_q("u1", []), "question_type": "unanswerable", "metadata": {"modality_focus": "unsupported"}}
    good, bad = {"sufficient": True, "p": 0.9}, {"sufficient": False, "p": 0.1}
    fake_agent.replies.update({
        "d1": _e2e_reply(["search_knowledge_base"], "Warsaw", _kb("The Office is in Warsaw"), sufficiency=good),
        "d2": _e2e_reply(["search_knowledge_base"], "Warsaw", _kb("The Office is in Warsaw"), sufficiency=bad),
        "d3": _e2e_reply(["search_knowledge_base"], "Warsaw", _kb("The Office is in Warsaw")),
        "u1": _e2e_reply(["search_knowledge_base"], REFUSAL_SENTENCE, _kb("Nothing"), sufficiency=bad),
    })

    out = ev.evaluate_e2e([_doc_q("d1"), _doc_q("d2"), _doc_q("d3"), unans], "n")

    assert [r["sufficiency"] for r in out["per_question"]] == [good, bad, None, bad]
    assert all(r["latency_s"] >= 0 for r in out["per_question"])
    assert out["metrics"]["avg_latency_s"] >= 0
    assert out["metrics"]["sufficiency_vs_correct"] == {
        "sufficient=True correct=True": 1,
        "sufficient=False correct=True": 2,
        "no_check correct=True": 1,
    }
    assert out["metrics"]["sufficiency_disagreements"] == ["d2"]


def test_last_sufficiency(ev):
    def tool(name="search_knowledge_base", tag=None, status="success"):
        kw = {"sufficiency": tag} if tag else {}
        return SimpleNamespace(type="tool", name=name, status=status, additional_kwargs=kw)

    first, last = {"sufficient": False, "p": 0.1}, {"sufficient": True, "p": 0.9}
    assert ev._last_sufficiency([tool(tag=first), tool(tag=last)]) == last
    assert ev._last_sufficiency([tool()]) is None
    assert ev._last_sufficiency([tool(name="answer_from_tables", tag=last)]) is None
    assert ev._last_sufficiency([tool(tag=first), tool(tag=last, status="error")]) == first


def test_e2e_records_first_status_and_first_token(ev, fake_agent):
    fake_agent.replies["d1"] = _reply(["search_knowledge_base"], "Warsaw")
    model = {"langgraph_node": "model"}
    fake_agent.chunks = [
        (SimpleNamespace(tool_call_chunks=[{"name": "search_knowledge_base", "args": ""}]), model),
        (SimpleNamespace(tool_call_chunks=[{"name": "AgentBlock", "args": '{"answer": "War'}]), model),
    ]

    row = ev.evaluate_e2e([_doc_q()], "n")["per_question"][0]

    assert row["first_status_s"] is not None
    assert row["first_token_s"] is not None


def test_e2e_records_failed_quotes_and_missing_markers(ev, fake_agent):
    source = {"id": "c1", "source": "a.pdf", "content": "The Office is in Warsaw"}
    tool = ToolMessage(
        content="", tool_call_id="1", name="search_knowledge_base", artifact={"source_type": "documents", "query": "q", "sources": [source]}
    )
    ai = SimpleNamespace(type="ai", tool_calls=[{"name": "search_knowledge_base"}], content="")
    response = AgentBlock(
        status="answered",
        answer="Warsaw",
        evidence=[
            Evidence(source_ref="S1", quote="Office is in Warsaw"),
            Evidence(source_ref="S1", quote="Office is in Paris"),
        ],
    )
    fake_agent.replies["d1"] = {
        "messages": [ai, tool],
        "structured_response": response,
        "ref_to_id": {"S1": "kb:c1"},
    }

    out = ev.evaluate_e2e([_doc_q()], "n")

    row = out["per_question"][0]
    assert row["failed_quotes"] == ["S1"]
    assert row["cited_answer"] == "Warsaw [1]"
    assert out["metrics"]["answers_with_failed_quotes"] == 1
    assert out["metrics"]["answers_without_markers"] == 1


def test_e2e_saves_each_row_during_the_run(ev, fake_agent, tmp_path):
    fake_agent.replies["d1"] = _reply(["search_knowledge_base"], "Warsaw")

    ev.evaluate_e2e([_doc_q()], "n")

    [partial] = tmp_path.glob("partial_*.jsonl")
    assert '"qa_id": "d1"' in partial.read_text()


def test_percentile_skips_rows_without_the_field(ev):
    rows = [{"t": 1.0}, {"t": None}, {"t": 3.0}, {}]
    assert ev._percentile(rows, "t", 0.5) == 3.0
    assert ev._percentile(rows, "t", 0.95) == 3.0
    assert ev._percentile([], "t", 0.5) is None


def test_judge_retry_recovers_from_provider_errors(ev, monkeypatch):
    monkeypatch.setattr(ev.time, "sleep", lambda seconds: None)
    outcomes = [RuntimeError("provider down"), RuntimeError("provider down"), "verdict"]

    def call():
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    assert ev._with_retries(call) == "verdict"


def test_judge_retry_gives_up_after_the_last_attempt(ev, monkeypatch):
    monkeypatch.setattr(ev.time, "sleep", lambda seconds: None)
    calls = []

    def call():
        calls.append(1)
        raise RuntimeError("provider down")

    with pytest.raises(RuntimeError):
        ev._with_retries(call)
    assert len(calls) == ev.JUDGE_ATTEMPTS
