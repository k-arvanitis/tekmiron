"""AgentBlock: a declined reply, like an abstained one, carries no text and no evidence."""

import pytest
from pydantic import ValidationError

from ai_learning_project.schemas import AgentBlock


def test_declined_is_valid_when_empty():
    assert AgentBlock(status="declined", answer="", evidence=[]).status == "declined"


def test_declined_with_an_answer_is_rejected():
    with pytest.raises(ValidationError):
        AgentBlock(status="declined", answer="Sure, deleted.", evidence=[])
