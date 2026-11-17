"""Table results are citable like documents: numbered, shown to the model, validated."""

from types import SimpleNamespace

import pytest
from langchain.messages import AIMessage, ToolMessage

from tekmiron.agent import update_citation_sources
from tekmiron.citations import finalize_answer
from tekmiron.errors import AnswerValidationError
from tekmiron.schemas import AgentBlock, Evidence
from tekmiron.sources import build_table_sources, collect_sources
from tekmiron.tools import excel

SQL = 'SELECT "min_gbp", "max_gbp" FROM "Salary_Bands_2026_Salary_Bands"'
RESULT = "[(49600, 62000)]"
TABLES = {"Salary_Bands_2026_Salary_Bands": ("Salary_Bands_2026", "Salary Bands")}


def _table_message(answer="£49600-£62000"):
    return ToolMessage(
        content=answer,
        tool_call_id="1",
        name="answer_from_tables",
        artifact={
            "source_type": "table",
            "sources": build_table_sources([SQL], [RESULT], TABLES),
        },
    )


def _answer(quote):
    return AgentBlock(
        status="answered",
        answer="The range is £49,600 to £62,000. [[cite:S1]]",
        evidence=[Evidence(source_ref="S1", quote=quote)],
    )


def test_table_result_gets_a_source_number_and_keeps_the_answer_line():
    update = update_citation_sources.before_model(
        {"messages": [_table_message()]}, None
    )

    [message] = update["messages"]
    assert message.content.startswith("£49600-£62000\n\n")
    assert '<source id="S1" file="Salary_Bands_2026">' in message.content
    assert f"Result: {RESULT}" in message.content
    assert list(update["ref_to_id"]) == ["S1"]


def test_numbering_is_shared_between_documents_and_tables():
    doc = ToolMessage(
        content="x",
        tool_call_id="0",
        name="search_knowledge_base",
        artifact={"sources": [{"id": "c1", "source": "a.pdf", "content": "text"}]},
    )

    update = update_citation_sources.before_model(
        {"messages": [doc, _table_message()]}, None
    )

    assert list(update["ref_to_id"]) == ["S1", "S2"]


def test_answer_quoting_the_result_row_is_accepted():
    update = update_citation_sources.before_model(
        {"messages": [_table_message()]}, None
    )
    sources = collect_sources(update["messages"])

    result = finalize_answer(_answer(RESULT), sources, update["ref_to_id"])

    assert result["answer"] == "The range is £49,600 to £62,000. [1]"
    assert result["sources"][0]["source"] == "Salary_Bands_2026"
    assert result["sources"][0]["headings"] == ["Salary Bands"]


def test_answer_quoting_only_the_formatted_answer_is_rejected():
    update = update_citation_sources.before_model(
        {"messages": [_table_message()]}, None
    )
    sources = collect_sources(update["messages"])

    with pytest.raises(AnswerValidationError, match="Quote does not match source: S1"):
        finalize_answer(_answer("£49,600 to £62,000"), sources, update["ref_to_id"])


def test_answer_from_tables_artifact_includes_citable_sources(monkeypatch):
    messages = [
        AIMessage(
            content="",
            tool_calls=[{"name": "run_sql", "args": {"sql": SQL}, "id": "c1"}],
        ),
        ToolMessage(content=RESULT, tool_call_id="c1", name="run_sql"),
        AIMessage(content="£49600-£62000"),
    ]
    monkeypatch.setattr(excel, "search_tables", lambda question, groups=None: TABLES)
    monkeypatch.setattr(excel, "load_tables", lambda sheets: None)
    monkeypatch.setattr(excel, "describe_table", lambda con, name: "table description")
    monkeypatch.setattr(excel, "ChatOpenRouter", lambda **kwargs: None)
    monkeypatch.setattr(
        excel, "create_agent", lambda **kwargs: SimpleNamespace(invoke=lambda _: {"messages": messages})
    )

    message = excel.answer_from_tables.invoke(
        {"name": "answer_from_tables", "args": {"question": "q"}, "id": "t1", "type": "tool_call"}
    )

    assert message.content == "£49600-£62000"
    assert message.artifact["sql_queries"] == [SQL]
    [source] = message.artifact["sources"]
    assert source["content"] == f"SQL: {SQL}\nResult: {RESULT}"


def test_a_lookup_citation_carries_the_rows_it_read():
    import duckdb

    con = duckdb.connect()
    con.execute(
        'CREATE TABLE "Salary_Bands_2026_Salary_Bands" AS SELECT * FROM (VALUES '
        "('IT', 'Senior', 49600, 62000), ('IT', 'Junior', 30000, 40000)) AS v(department, level, min_gbp, max_gbp)"
    )
    lookup = 'SELECT min_gbp, max_gbp FROM "Salary_Bands_2026_Salary_Bands" WHERE level = \'Senior\''
    total = 'SELECT SUM(min_gbp) FROM "Salary_Bands_2026_Salary_Bands"'

    [looked_up, summed] = build_table_sources([lookup, total], [RESULT, "[(79600,)]"], TABLES, con)

    assert looked_up["table"]["rows"] == [{"row": 0, "cells": ["IT", "Senior", 49600, 62000]}]
    assert summed["table"] is None
