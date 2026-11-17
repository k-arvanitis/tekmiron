from pathlib import Path
from unittest.mock import patch

from tekmiron import preview


def test_preview_sits_next_to_the_original():
    assert preview.preview_path(Path("/u/doc_1/deck.pptx")) == Path("/u/doc_1/deck.preview.pdf")


def test_only_office_files_are_converted(tmp_path):
    with patch.object(preview.subprocess, "run") as run:
        preview.make_preview(tmp_path / "report.pdf")
        preview.make_preview(tmp_path / "sales.xlsx")
    run.assert_not_called()


def test_conversion_renames_libreoffice_output(tmp_path):
    deck = tmp_path / "deck.pptx"
    deck.write_bytes(b"x")

    def fake_soffice(*args, **kwargs):
        (tmp_path / "deck.pdf").write_bytes(b"%PDF")

    with patch.object(preview.subprocess, "run", side_effect=fake_soffice):
        preview.make_preview(deck)

    assert (tmp_path / "deck.preview.pdf").read_bytes() == b"%PDF"


def test_a_failed_conversion_is_logged_not_raised(tmp_path):
    with patch.object(preview.subprocess, "run", side_effect=OSError("no soffice")):
        preview.make_preview(tmp_path / "deck.pptx")
