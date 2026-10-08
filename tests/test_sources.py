from langchain.messages import ToolMessage

from ai_learning_project.sources import (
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
