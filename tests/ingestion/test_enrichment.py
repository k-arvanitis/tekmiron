import json

from ai_learning_project.ingestion.enrichment import (
    build_figure_prefix,
    find_chunk_picture_refs,
    load_figure_registry,
)


def test_find_chunk_picture_refs_returns_picture_refs():
    chunk = {
        "meta": {
            "doc_items": [
                {"label": "picture", "self_ref": "#/pictures/1"},
                {"label": "text", "self_ref": "#/texts/1"},
                {"label": "picture", "self_ref": "#/pictures/2"},
            ]
        }
    }

    assert find_chunk_picture_refs(chunk) == ["#/pictures/1", "#/pictures/2"]


def test_find_chunk_picture_refs_dedupes_and_preserves_order():
    chunk = {
        "meta": {
            "doc_items": [
                {"label": "picture", "self_ref": "#/pictures/2"},
                {"label": "picture", "self_ref": "#/pictures/1"},
                {"label": "picture", "self_ref": "#/pictures/2"},
            ]
        }
    }

    assert find_chunk_picture_refs(chunk) == ["#/pictures/2", "#/pictures/1"]


def test_find_chunk_picture_refs_empty_when_no_meta():
    assert find_chunk_picture_refs({}) == []


def test_build_figure_prefix_empty_when_no_figures():
    assert build_figure_prefix([]) == ""


def test_build_figure_prefix_includes_all_present_fields():
    figures = [
        {
            "figure_id": "fig-3",
            "picture_ref": "#/pictures/2",
            "document": "annual_report.pdf",
            "page": 12,
            "caption": "Quarterly revenue by region",
        }
    ]

    assert build_figure_prefix(figures) == (
        "Figure: fig-3\n"
        "Picture reference: #/pictures/2\n"
        "Document: annual_report.pdf\n"
        "Page: 12\n"
        "Caption: Quarterly revenue by region"
    )


def test_build_figure_prefix_omits_missing_optional_fields():
    figures = [{"figure_id": "fig-1", "picture_ref": "#/pictures/1"}]

    assert build_figure_prefix(figures) == (
        "Figure: fig-1\nPicture reference: #/pictures/1"
    )


def test_build_figure_prefix_keeps_page_zero():
    figures = [{"figure_id": "fig-1", "picture_ref": "#/pictures/1", "page": 0}]

    assert "Page: 0" in build_figure_prefix(figures)


def test_load_figure_registry_missing_file_returns_empty_dict(tmp_path):
    assert load_figure_registry(tmp_path) == {}


def test_load_figure_registry_keys_by_picture_ref(tmp_path):
    figures_dir = tmp_path / "figures"
    figures_dir.mkdir()
    figures = [
        {"picture_ref": "#/pictures/1", "figure_id": "fig-1"},
        {"picture_ref": "#/pictures/2", "figure_id": "fig-2"},
    ]
    (figures_dir / "figures.jsonl").write_text(
        "\n".join(json.dumps(figure) for figure in figures) + "\n",
        encoding="utf-8",
    )

    registry = load_figure_registry(tmp_path)

    assert registry["#/pictures/1"]["figure_id"] == "fig-1"
    assert registry["#/pictures/2"]["figure_id"] == "fig-2"


def test_load_figure_registry_skips_blank_lines_and_missing_ref(tmp_path):
    figures_dir = tmp_path / "figures"
    figures_dir.mkdir()
    (figures_dir / "figures.jsonl").write_text(
        '{"figure_id": "no-ref"}\n'
        "\n"
        '{"picture_ref": "#/pictures/1", "figure_id": "fig-1"}\n',
        encoding="utf-8",
    )

    registry = load_figure_registry(tmp_path)

    assert list(registry.keys()) == ["#/pictures/1"]
