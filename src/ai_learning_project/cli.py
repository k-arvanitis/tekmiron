"""Provide an interactive terminal interface for conversing with the agent."""

import os

from ai_learning_project.agent import agent
from ai_learning_project.citations import finalize_answer, format_source_reference
from ai_learning_project.errors import AnswerGenerationError, AnswerValidationError
from ai_learning_project.sources import collect_sources


def main():
    config = {"configurable": {"thread_id": "terminal-session"}}

    print("Start chatting. Type 'exit' or 'quit' to stop.")

    while True:
        try:
            user_message = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_message:
            continue

        if user_message.lower() in {"exit", "quit"}:
            print("Goodbye!")
            break

        try:
            result = agent.invoke(
                {"messages": [{"role": "user", "content": user_message}]}, config=config
            )
        except AnswerGenerationError as error:
            print(f"\nAgent: Could not produce a valid answer ({error}). Try again.")
            continue

        # Set AGENT_DEBUG=1 to print each turn's full message trace
        # (reasoning, tool calls with args, tool responses) before the answer.
        if os.environ.get("AGENT_DEBUG"):
            for message in result["messages"]:
                message.pretty_print()

        try:
            response = result.get("structured_response")
            if response is None:
                raise AnswerGenerationError("Agent did not return a structured response.")
            final_response = finalize_answer(
                response=response,
                sources=collect_sources(result["messages"]),
                ref_to_id=result.get("ref_to_id", {}),
            )
        except (AnswerGenerationError, AnswerValidationError) as error:
            print(f"\nAgent: Could not produce a valid answer ({error}). Try again.")
            continue

        print(f"\nAgent: {final_response['answer']}")

        if final_response["sources"]:
            print("\nSources:")

            for source in final_response["sources"]:
                print(format_source_reference(source))


if __name__ == "__main__":
    main()
