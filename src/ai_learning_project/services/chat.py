import json
import logging
from typing import Any

from langchain.agents import create_agent
from langchain.agents.structured_output import StructuredOutputError, ToolStrategy

from ai_learning_project.agent import agent, model
from ai_learning_project.citations import AnswerValidationError, finalize_answer
from ai_learning_project.schemas import AgentBlock
from ai_learning_project.sources import collect_sources, make_source_id

logger = logging.getLogger(__name__)


def run_chat(message: str, thread_id: str) -> dict[str, Any]:
    """Run one chat turn and return its answer and source information."""
    config = {
        "configurable": {
            "thread_id": thread_id,
        }
    }

    result = agent.invoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": message,
                }
            ]
        },
        config=config,
    )

    response = result.get("structured_response")
    if response is None:
        raise ValueError("Agent did not return a structured response.")

    retrieved_sources = collect_sources(result["messages"])

    final_answer = finalize_answer(
        response=response,
        sources=retrieved_sources,
        ref_to_id=result.get("ref_to_id", {}),
    )

    return final_answer
