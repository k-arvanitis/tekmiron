import logging
from typing import Any

from ai_learning_project.agent import agent
from ai_learning_project.citations import finalize_answer
from ai_learning_project.db import chats
from ai_learning_project.errors import AnswerGenerationError
from ai_learning_project.sources import collect_sources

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
        raise AnswerGenerationError("Agent did not return a structured response.")

    retrieved_sources = collect_sources(result["messages"])

    final_answer = finalize_answer(
        response=response,
        sources=retrieved_sources,
        ref_to_id=result.get("ref_to_id", {}),
    )

    chats.add_turn(thread_id, message, final_answer["answer"], final_answer["sources"])

    return final_answer


def delete_conversation(thread_id: str) -> bool:
    """Delete a chat's agent memory and history; False if the chat is unknown."""
    if not chats.get_turns(thread_id):
        return False
    # History goes last: if this fails, the chat still exists to retry from.
    agent.checkpointer.delete_thread(thread_id)
    chats.delete_turns(thread_id)
    return True
