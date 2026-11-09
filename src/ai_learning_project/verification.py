"""Check that each sentence of an answer is supported by its cited sources."""

from typing import Literal

from langchain_openrouter import ChatOpenRouter
from pydantic import BaseModel

from ai_learning_project.config import VERIFIER_MODEL, VERIFIER_TIMEOUT_MS
from ai_learning_project.prompts import VERIFIER_PROMPT


class SentenceCheck(BaseModel):
    sentence: str
    evidence: str  # before the verdict, so the model looks first and then decides
    verdict: Literal["supported", "contradicted", "not_found"]


class AnswerCheck(BaseModel):
    sentences: list[SentenceCheck]


def find_unsupported(final_answer: dict) -> list[str]:
    """The sentences of a finished answer that its cited sources do not support."""
    passages = [
        f"File: {source['source']}\n{passage['content']}"
        for source in final_answer["sources"]
        for passage in source["passages"]
    ]
    # A refusal cites nothing, so there is nothing to check.
    if not passages:
        return []

    # No retries: a missed check only costs one log line. Thinking off: with the model
    # default, calls took up to 99 s and 1.5% had no usable output (2026-11-09 test).
    checker = ChatOpenRouter(
        model=VERIFIER_MODEL,
        temperature=0,
        timeout=VERIFIER_TIMEOUT_MS,
        max_retries=0,
        reasoning={"effort": "none"},
    ).with_structured_output(AnswerCheck)
    check = checker.invoke(
        VERIFIER_PROMPT.format(
            sources="\n\n".join(passages), answer=final_answer["answer"]
        )
    )
    return [s.sentence for s in check.sentences if s.verdict != "supported"]
