from types import SimpleNamespace

import pytest
from langchain.messages import AIMessage

from ai_learning_project.agent import retry_empty_reply
from ai_learning_project.errors import AnswerGenerationError


def _reply(text, tool_calls=()):
    return SimpleNamespace(result=[AIMessage(content=text, tool_calls=list(tool_calls))])


def _run(replies):
    calls = iter(replies)
    handler = lambda request: next(calls)
    return retry_empty_reply.wrap_model_call(None, handler), calls


def test_retries_until_text():
    out, _ = _run([_reply(""), _reply("  "), _reply("Warsaw")])
    assert out.result[-1].text == "Warsaw"


def test_tool_call_counts_as_a_reply():
    tool_call = {"name": "search_knowledge_base", "args": {}, "id": "call-1"}
    out, calls = _run([_reply("", [tool_call]), _reply("never")])
    assert out.result[-1].tool_calls
    assert next(calls).result[-1].text == "never"  # no second call was made


def test_gives_up_after_the_retry_limit():
    with pytest.raises(AnswerGenerationError):
        _run([_reply("")] * 3)
