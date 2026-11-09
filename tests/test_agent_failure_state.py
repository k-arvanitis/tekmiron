"""Check what a failed turn leaves in the thread, with a fake model and no network."""

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain.agents.structured_output import ToolStrategy
from langchain.messages import AIMessage, ToolMessage
from langchain.tools import tool
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import Field

from ai_learning_project.schemas import AgentBlock


@tool
def dummy_tool() -> str:
    """Return a constant."""
    return "ok"


class ScriptedModel(BaseChatModel):
    """Pop one scripted reply per call; once empty, call dummy_tool forever."""

    script: list[AIMessage] = Field(default_factory=list)
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls += 1
        reply = self.script.pop(0) if self.script else _tool_call("dummy_tool", {})
        return ChatResult(generations=[ChatGeneration(message=reply)])


def _tool_call(name, args):
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": f"call-{name}"}]
    )


def _abstain():
    return _tool_call("AgentBlock", {"status": "abstained", "answer": "", "evidence": []})


def _agent(model, checkpointer=None):
    return create_agent(
        model=model,
        tools=[dummy_tool],
        middleware=[ModelCallLimitMiddleware(run_limit=3, exit_behavior="end")],
        checkpointer=checkpointer or InMemorySaver(),
        response_format=ToolStrategy(AgentBlock),
    )


def _dangling_tool_call_ids(messages):
    answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
    return [
        call["id"]
        for m in messages
        if isinstance(m, AIMessage)
        for call in m.tool_calls
        if call["id"] not in answered
    ]


def _turn(agent, thread_id="t1"):
    return agent.invoke(
        {"messages": [{"role": "user", "content": "question"}]},
        config={"configurable": {"thread_id": thread_id}},
    )


def test_model_call_limit_ends_the_turn_without_a_structured_response():
    model = ScriptedModel()

    result = _turn(_agent(model))

    assert result.get("structured_response") is None
    assert model.calls == 3


def test_failed_turn_leaves_no_dangling_tool_calls_and_next_turn_works():
    model = ScriptedModel()
    agent = _agent(model)

    first = _turn(agent)
    assert _dangling_tool_call_ids(first["messages"]) == []

    model.script = [_abstain()]
    second = _turn(agent)

    assert second["structured_response"].status == "abstained"
    assert _dangling_tool_call_ids(second["messages"]) == []


def test_turn_that_hits_the_limit_abstains_instead_of_failing():
    from ai_learning_project.agent import abstain_if_no_answer

    model = ScriptedModel()
    agent = create_agent(
        model=model,
        tools=[dummy_tool],
        middleware=[
            abstain_if_no_answer,
            ModelCallLimitMiddleware(run_limit=3, exit_behavior="end"),
        ],
        checkpointer=InMemorySaver(),
        response_format=ToolStrategy(AgentBlock),
    )

    result = _turn(agent)

    assert result["structured_response"].status == "abstained"
    assert model.calls == 3
