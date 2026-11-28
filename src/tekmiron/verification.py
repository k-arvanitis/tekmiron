"""Check that each sentence of an answer is supported by its cited sources."""

import re
from typing import Literal

from langchain_openrouter import ChatOpenRouter
from pydantic import BaseModel

from tekmiron.config import VERIFIER_MODEL, VERIFIER_TIMEOUT_MS
from tekmiron.prompts import VERIFIER_PROMPT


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

    # No retries: a missed check only costs one log line. Thinking "low": the model
    # default took up to 99 s and 1.5% had no usable output (2026-11-09 test), and
    # glm-5.3-flash refuses "none" on every provider (400, checked 2026-11-16).
    checker = ChatOpenRouter(
        model=VERIFIER_MODEL,
        temperature=0,
        timeout=VERIFIER_TIMEOUT_MS,
        max_retries=0,
        reasoning={"effort": "low"},
    ).with_structured_output(AnswerCheck)
    check = checker.invoke(
        VERIFIER_PROMPT.format(
            sources="\n\n".join(passages), answer=final_answer["answer"]
        )
    )
    # The splitter sometimes returns a lone "[1]" as a sentence; it carries no claim.
    return [
        s.sentence
        for s in check.sentences
        if s.verdict != "supported" and re.sub(r"\[\d+\]|\W", "", s.sentence)
    ]
