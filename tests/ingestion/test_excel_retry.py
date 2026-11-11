"""The cleanup model's empty reply is retried once, without calling the real model."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

GOOD = (
    '{"metadata_rows": [], "header_rows": [0], "units_row": null,'
    ' "data_start_row": 1, "notes": [], "table_description": "t"}'
)


def reply(text):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


@pytest.fixture
def excel(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    from ai_learning_project.ingestion import excel

    monkeypatch.setattr(excel, "client", Mock())
    return excel


def test_an_empty_reply_is_retried_once(excel):
    excel.client.chat.completions.create.side_effect = [reply("{}"), reply(GOOD)]

    metadata = excel._sheet_metadata("prompt", "sheet", "file")

    assert metadata.header_rows == [0]
    assert excel.client.chat.completions.create.call_count == 2


def test_two_empty_replies_still_fail(excel):
    excel.client.chat.completions.create.side_effect = [reply("{}"), reply("{}")]

    with pytest.raises(ValidationError):
        excel._sheet_metadata("prompt", "sheet", "file")
