from types import SimpleNamespace

import httpx
import pytest
from langchain.messages import AIMessage
from openrouter.errors import OpenRouterError

from tekmiron.agent import retry_empty_reply
from tekmiron.errors import AnswerGenerationError
from tekmiron.prompts import INVALID_TOOL_CALL_NOTE, NO_TOOL_CALL_NOTE

TOOL_CALL = {"name": "AgentBlock", "args": {}, "id": "call-1"}


class FakeRequest:
    def __init__(self, messages=(), model_settings=None):
        self.messages = list(messages)
        self.model_settings = model_settings or {}

    def override(self, messages=None, model_settings=None):
        return FakeRequest(
            self.messages if messages is None else messages,
            self.model_settings if model_settings is None else model_settings,
        )


class FakeProviderError(OpenRouterError):
    def __init__(self, message="Provider returned error"):
        object.__setattr__(self, "message", message)
        object.__setattr__(self, "body", message)


def _reply(text, tool_calls=(), finish_reason="stop"):
    message = AIMessage(
        content=text,
        tool_calls=list(tool_calls),
        response_metadata={"finish_reason": finish_reason},
    )
    return SimpleNamespace(result=[message])


def _run(replies, seen=None):
    calls = iter(replies)

    def handler(request):
        if seen is not None:
            seen.append(request)
        reply = next(calls)
        if isinstance(reply, Exception):
            raise reply
        return reply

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


def test_cutoff_is_retried_with_thinking_off():
    seen = []
    out, _ = _run([_reply("", finish_reason="length"), _reply("", [TOOL_CALL])], seen)
    assert out.result[-1].tool_calls
    assert "reasoning" not in seen[0].model_settings
    assert seen[1].model_settings["reasoning"] == {"effort": "none"}


def test_provider_error_is_retried():
    out, _ = _run([FakeProviderError(), _reply("", [TOOL_CALL])])
    assert out.result[-1].tool_calls


def test_reasoning_mandatory_error_is_retried_with_low_reasoning():
    seen = []
    error = FakeProviderError("Reasoning is mandatory for this endpoint and cannot be disabled.")
    out, _ = _run([error, _reply("", [TOOL_CALL])], seen)
    assert out.result[-1].tool_calls
    assert seen[1].model_settings["reasoning"] == {"effort": "low"}


def test_provider_error_every_time_is_raised():
    with pytest.raises(FakeProviderError):
        _run([FakeProviderError()] * 3)


def test_unparseable_tool_call_is_retried_with_the_parse_error():
    broken = AIMessage(
        content="",
        invalid_tool_calls=[
            {"name": "AgentBlock", "args": '{"status": "answ', "id": "call-1", "error": "bad JSON"}
        ],
        response_metadata={"finish_reason": "tool_calls"},
    )
    seen = []
    out, _ = _run([SimpleNamespace(result=[broken]), _reply("", [TOOL_CALL])], seen)
    assert out.result[-1].tool_calls
    retry_messages = seen[1].messages
    assert retry_messages == [retry_messages[0]]  # the broken reply is not sent back
    assert retry_messages[0].text == INVALID_TOOL_CALL_NOTE.format(error="bad JSON")


def test_read_timeout_is_retried():
    out, _ = _run([httpx.ReadTimeout("timed out"), _reply("", [TOOL_CALL])])
    assert out.result[-1].tool_calls
