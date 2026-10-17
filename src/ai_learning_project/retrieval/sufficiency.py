import os

import dotenv
import requests
from langchain_openrouter import ChatOpenRouter
from pydantic import BaseModel

from ai_learning_project.config import (
    JUDGE_MODEL,
    SUFFICIENCY_ACCEPT_ABOVE,
    SUFFICIENCY_REJECT_BELOW,
)

dotenv.load_dotenv()


class Verdict(BaseModel):
    sufficient: bool


SUFFICIENT_Q = {
    "sufficient": {
        "type": "noul",
                "instructions": "Do the sources contain the evidence needed to answer every part of the question?",
                "criteria": {
                    "true": "Every document, entity or fact the question asks about has a source that supports the answer.",
                    "false": "At least one document, entity or fact the question asks about has no supporting source.",
                },
    },
}


def jev_score(question: str, chunks: list[str]) -> float:

    state = f"Question: {question}\n\nSources:\n" + "\n\n".join(chunks)
    response = requests.post(
        "https://openrouter.ai/api/alpha/decisions",
        headers={
            "Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}",
            "Content-Type": "application/json",
        },
        json={
            "model": "typesafe/jev-1.13",
            "state": state,
            "questions": SUFFICIENT_Q
        },
        timeout=30
    )
    response.raise_for_status()
    return response.json()["answers"]["sufficient"]["noul"]


_llm = ChatOpenRouter(
    model=JUDGE_MODEL, temperature=0).with_structured_output(Verdict)


def llm_sufficient(question: str, chunks: list[str]) -> bool:
    return _llm.invoke(
        f"Question: {question}\n\nSources:\n" + "\n\n".join(chunks)
        + "\n\nDo the sources contain the evidence needed to answer every part of the question? "
        "Answer false if any document, entity or fact the question asks about has no supporting source."
    ).sufficient


def is_sufficient(question: str, chunks: list[str]) -> tuple[bool, float]:
    p = jev_score(question, chunks)
    if p >= SUFFICIENCY_ACCEPT_ABOVE:
        return True, p
    if p <= SUFFICIENCY_REJECT_BELOW:
        return False, p
    return llm_sufficient(question, chunks), p
