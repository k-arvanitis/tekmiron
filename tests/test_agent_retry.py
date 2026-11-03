from types import SimpleNamespace

import pytest
from langchain.messages import AIMessage

from ai_learning_project.agent import retry_empty_reply
from ai_learning_project.errors import AnswerGenerationError
from ai_learning_project.prompts import NO_TOOL_CALL_NOTE

TOOL_CALL = {"name": "AgentBlock", "args": {}, "id": "call-1"}


class FakeRequest:
    def __init__(self, messages=()):
        self.messages = list(messages)

    def override(self, messages):
        return FakeRequest(messages)


def _reply(text, tool_calls=()):
    return SimpleNamespace(result=[AIMessage(content=text, tool_calls=list(tool_calls))])


def _run(replies, seen=None):
    calls = iter(replies)

    def handler(request):
        if seen is not None:
            seen.append(request)
        return next(calls)

    return retry_empty_reply.wrap_model_call(FakeRequest(), handler), calls


def test_retries_until_tool_call():
    out, _ = _run([_reply(""), _reply("  "), _reply("", [TOOL_CALL])])
    assert out.result[-1].tool_calls


def test_plain_text_reply_is_retried_with_a_reminder():
    seen = []
    out, _ = _run([_reply("Warsaw"), _reply("", [TOOL_CALL])], seen)
    assert out.result[-1].tool_calls
    assert seen[0].messages == []
    retry_messages = seen[1].messages
    assert retry_messages[0].text == "Warsaw"
    assert retry_messages[1].text == NO_TOOL_CALL_NOTE


def test_tool_call_counts_as_a_reply():
    out, calls = _run([_reply("", [TOOL_CALL]), _reply("never")])
    assert out.result[-1].tool_calls
    assert next(calls).result[-1].text == "never"  # no second call was made


def test_gives_up_after_the_retry_limit():
    with pytest.raises(AnswerGenerationError):
        _run([_reply("")] * 3)


def test_plain_text_every_time_gives_up():
    with pytest.raises(AnswerGenerationError):
        _run([_reply("Warsaw")] * 3)
