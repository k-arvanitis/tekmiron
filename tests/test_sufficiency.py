import pytest
from langchain.messages import HumanMessage, ToolMessage

from ai_learning_project import agent
from ai_learning_project.prompts import SUFFICIENCY_NOTE
from ai_learning_project.retrieval import sufficiency


def _no_llm(*args):
    raise AssertionError("LLM must not be called")


def test_accepts_above_threshold(monkeypatch):
    monkeypatch.setattr(sufficiency, "jev_score", lambda q, c: 0.9)
    monkeypatch.setattr(sufficiency, "llm_sufficient", _no_llm)
    assert sufficiency.is_sufficient("q", ["c"]) == (True, 0.9)


def test_rejects_below_threshold(monkeypatch):
    monkeypatch.setattr(sufficiency, "jev_score", lambda q, c: 0.1)
    monkeypatch.setattr(sufficiency, "llm_sufficient", _no_llm)
    assert sufficiency.is_sufficient("q", ["c"]) == (False, 0.1)


@pytest.mark.parametrize("verdict", [True, False])
def test_middle_band_escalates_to_llm(monkeypatch, verdict):
    monkeypatch.setattr(sufficiency, "jev_score", lambda q, c: 0.5)
    monkeypatch.setattr(sufficiency, "llm_sufficient", lambda q, c: verdict)
    assert sufficiency.is_sufficient("q", ["c"]) == (verdict, 0.5)


def test_jev_error_propagates(monkeypatch):
    def boom(q, c):
        raise RuntimeError("jev down")

    monkeypatch.setattr(sufficiency, "jev_score", boom)
    with pytest.raises(RuntimeError):
        sufficiency.is_sufficient("q", ["c"])


def _search(name="search_knowledge_base", tool_call_id="1"):
    return ToolMessage(
        content="chunks", name=name, tool_call_id=tool_call_id,
        artifact={"sources": [{"id": 1, "source": "a.pdf", "content": "text"}]},
    )


def _run(*tool_messages):
    state = {"messages": [HumanMessage("q"), *tool_messages]}
    return agent.check_sufficiency.before_model(state, None)


def test_insufficient_appends_note_to_last_and_tags_all(monkeypatch):
    monkeypatch.setattr(agent, "is_sufficient", lambda q, c: (False, 0.2))
    first, last = _search(tool_call_id="1"), _search(tool_call_id="2")
    out = _run(first, last)["messages"]
    assert [m.tool_call_id for m in out] == ["1", "2"]
    assert out[0].content == "chunks"
    assert out[1].content.endswith(SUFFICIENCY_NOTE)
    for m in out:
        assert m.additional_kwargs["sufficiency"] == {"sufficient": False, "p": 0.2}


def test_sufficient_keeps_content_and_tags(monkeypatch):
    monkeypatch.setattr(agent, "is_sufficient", lambda q, c: (True, 0.95))
    (out,) = _run(_search())["messages"]
    assert out.content == "chunks"
    assert out.additional_kwargs["sufficiency"] == {"sufficient": True, "p": 0.95}


def test_check_failure_returns_none(monkeypatch):
    def boom(q, c):
        raise RuntimeError("jev down")

    monkeypatch.setattr(agent, "is_sufficient", boom)
    assert _run(_search()) is None


def test_other_tools_are_not_checked(monkeypatch):
    monkeypatch.setattr(agent, "is_sufficient", _no_llm)
    assert _run(_search(name="answer_from_tables")) is None
