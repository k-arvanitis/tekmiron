"""The agent may only search. Adding a tool that can change anything must break this test."""

from ai_learning_project.agent import AGENT_TOOLS


def test_the_agent_has_only_the_two_read_only_tools():
    assert [tool.name for tool in AGENT_TOOLS] == ["search_knowledge_base", "answer_from_tables"]
