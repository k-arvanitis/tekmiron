from langchain.messages import ToolMessage

from ai_learning_project.sources import (
    build_table_sources,
    collect_sources,
    format_sources_for_model,
    make_source_id,
)


def test_make_source_id_prefixes_with_kb():
    assert make_source_id("1a2b3c4d") == "kb:1a2b3c4d"


def test_format_sources_for_model_wraps_content_with_id():
    sources = [{"id": "1a2b3c4d", "content": "Photosynthesis converts light."}]

    assert format_sources_for_model(sources) == (
        '<source id="kb:1a2b3c4d">\nPhotosynthesis converts light.\n</source>'
    )


def test_format_sources_for_model_joins_multiple_sources():
    sources = [
        {"id": "aaa", "content": "First chunk."},
        {"id": "bbb", "content": "Second chunk."},
    ]

    formatted = format_sources_for_model(sources)

    assert formatted == (
        '<source id="kb:aaa">\nFirst chunk.\n</source>'
        "\n\n"
        '<source id="kb:bbb">\nSecond chunk.\n</source>'
    )


def test_format_sources_for_model_includes_file_name_when_known():
    sources = [{"id": "aaa", "content": "Chunk.", "source": "Policy_2026.pdf"}]

    assert format_sources_for_model(sources) == (
        '<source id="kb:aaa" file="Policy_2026.pdf">\nChunk.\n</source>'
    )


def test_format_sources_for_model_empty_content_omits_none():
    sources = [{"id": "aaa"}]

    assert "None" not in format_sources_for_model(sources)


def test_collect_sources_ignores_non_tool_messages():
    assert collect_sources([{"not": "a tool message"}]) == []


def test_collect_sources_ignores_other_tool_names():
    message = ToolMessage(
        content="",
        name="some_other_tool",
        tool_call_id="1",
        artifact={"sources": [{"id": "aaa"}]},
    )

    assert collect_sources([message]) == []


def test_collect_sources_reads_search_knowledge_base_artifact():
    message = ToolMessage(
        content="",
        name="search_knowledge_base",
        tool_call_id="1",
        artifact={"sources": [{"id": "aaa", "content": "chunk"}]},
    )

    sources = collect_sources([message])

    assert sources == [{"id": "aaa", "content": "chunk"}]


def test_collect_sources_dedupes_same_id_keeping_first_occurrence():
    message_1 = ToolMessage(
        content="",
        name="search_knowledge_base",
        tool_call_id="1",
        artifact={"sources": [{"id": "aaa", "content": "first"}]},
    )
    message_2 = ToolMessage(
        content="",
        name="search_knowledge_base",
        tool_call_id="2",
        artifact={"sources": [{"id": "aaa", "content": "second"}]},
    )

    sources = collect_sources([message_1, message_2])

    assert len(sources) == 1
    assert sources[0]["content"] == "first"


TABLES = {"Salary_Bands_2026_Salary_Bands": ("Salary_Bands_2026", "Salary Bands")}
SALARY_SQL = (
    'SELECT "min_gbp", "max_gbp" FROM "Salary_Bands_2026_Salary_Bands" '
    "WHERE \"level\" = 'Senior'"
)


def test_build_table_sources_cites_sql_and_raw_result_with_file_and_sheet():
    [source] = build_table_sources([SALARY_SQL], ["[(49600, 62000)]"], TABLES)

    assert source["content"] == f"SQL: {SALARY_SQL}\nResult: [(49600, 62000)]"
    assert source["source"] == "Salary_Bands_2026"
    assert source["headings"] == ["Salary Bands"]


def test_build_table_sources_skips_failed_and_empty_results():
    sources = build_table_sources(
        ["bad", "multi", "none", SALARY_SQL],
        ["SQL error: nope", "Only a single SELECT or WITH query is allowed.", "0 rows", "[(1,)]"],
        TABLES,
    )

    assert [s["content"].split("\n")[0] for s in sources] == [f"SQL: {SALARY_SQL}"]
    assert sources[0]["retrieval_rank"] == 1


def test_build_table_sources_ids_follow_the_content():
    a, b = build_table_sources([SALARY_SQL, SALARY_SQL], ["[(1,)]", "[(2,)]"], TABLES)
    (again,) = build_table_sources([SALARY_SQL], ["[(1,)]"], TABLES)

    assert a["id"] == again["id"] != b["id"]


def test_build_table_sources_unknown_table_has_no_file():
    [source] = build_table_sources(["SELECT 1"], ["[(1,)]"], TABLES)

    assert source["source"] is None and source["headings"] is None


def test_collect_sources_reads_answer_from_tables_artifact():
    [source] = build_table_sources([SALARY_SQL], ["[(49600, 62000)]"], TABLES)
    message = ToolMessage(
        content="£49600-£62000",
        tool_call_id="1",
        name="answer_from_tables",
        artifact={"source_type": "table", "sources": [source]},
    )

    assert collect_sources([message]) == [source]


def test_source_tag_shows_issue_date_when_known():
    tag = format_sources_for_model(
        [{"id": 1, "source": "policy.pdf", "issued": "2026-01-01", "content": "text"}]
    )
    assert '<source id="kb:1" file="policy.pdf" issued="2026-01-01">' in tag
