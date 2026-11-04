from docling_core.types.doc import (
    BoundingBox,
    CoordOrigin,
    DocItemLabel,
    DoclingDocument,
    ProvenanceItem,
)

from ai_learning_project.ingestion.ocr import (
    SelectivePictureSerializerProvider,
    _is_duplicate_picture_label,
    _is_text_heavy_picture,
    _items_are_spatially_close,
    _normalize_extracted_text,
)


def _bbox(l, t, r, b):
    return BoundingBox(l=l, t=t, r=r, b=b, coord_origin=CoordOrigin.TOPLEFT)


def _prov(l, t, r, b, page_no=1):
    return ProvenanceItem(page_no=page_no, charspan=(0, 0), bbox=_bbox(l, t, r, b))


def test_normalize_extracted_text_collapses_whitespace_and_casefolds():
    assert _normalize_extracted_text("  Figure   1:\nCaption  ") == "figure 1: caption"


def test_items_are_spatially_close_when_overlapping():
    document = DoclingDocument(name="test")
    picture = document.add_picture(prov=_prov(0, 100, 200, 0))
    text = document.add_text(
        label=DocItemLabel.TEXT, text="Fig 1", prov=_prov(0, 100, 200, 90)
    )

    assert _items_are_spatially_close(text, picture) is True


def test_items_are_spatially_close_false_when_far_apart():
    document = DoclingDocument(name="test")
    picture = document.add_picture(prov=_prov(0, 100, 200, 0))
    text = document.add_text(
        label=DocItemLabel.TEXT, text="Far away", prov=_prov(0, 500, 200, 490)
    )

    assert _items_are_spatially_close(text, picture) is False


def test_items_are_spatially_close_false_on_different_pages():
    document = DoclingDocument(name="test")
    picture = document.add_picture(prov=_prov(0, 100, 200, 0, page_no=1))
    text = document.add_text(
        label=DocItemLabel.TEXT,
        text="Fig 1",
        prov=_prov(0, 100, 200, 90, page_no=2),
    )

    assert _items_are_spatially_close(text, picture) is False


def test_is_duplicate_picture_label_true_when_label_repeated_in_picture():
    document = DoclingDocument(name="test")
    picture = document.add_picture(prov=_prov(0, 100, 200, 0))
    document.add_text(
        label=DocItemLabel.TEXT,
        text="Figure 1",
        prov=_prov(10, 90, 100, 80),
        parent=picture,
    )
    duplicate_label = document.add_text(
        label=DocItemLabel.TEXT, text="Figure 1", prov=_prov(0, 100, 200, 90)
    )

    assert _is_duplicate_picture_label(duplicate_label, document) is True


def test_is_duplicate_picture_label_false_for_unrelated_prose():
    document = DoclingDocument(name="test")
    picture = document.add_picture(prov=_prov(0, 100, 200, 0))
    document.add_text(
        label=DocItemLabel.TEXT,
        text="Figure 1",
        prov=_prov(10, 90, 100, 80),
        parent=picture,
    )
    unique_text = document.add_text(
        label=DocItemLabel.TEXT,
        text="Some unrelated longer sentence about nothing",
        prov=_prov(0, 100, 200, 90),
    )

    assert _is_duplicate_picture_label(unique_text, document) is False


def test_is_text_heavy_picture_true_for_prose_screenshot():
    prose_sentence = (
        "This paragraph contains many words forming an actual readable sentence "
        "about the subject matter discussed at great length in this screenshot of "
        "prose describing the topic in full detail for the reader to understand."
    )
    document = DoclingDocument(name="test")
    picture = document.add_picture(prov=_prov(0, 100, 200, 0))
    document.add_text(
        label=DocItemLabel.TEXT,
        text=prose_sentence,
        prov=_prov(0, 100, 200, 90),
        parent=picture,
    )
    document.add_text(
        label=DocItemLabel.TEXT,
        text=prose_sentence,
        prov=_prov(0, 90, 200, 80),
        parent=picture,
    )

    assert _is_text_heavy_picture(picture, document) is True


def test_is_text_heavy_picture_false_for_chart_with_many_short_labels():
    document = DoclingDocument(name="test")
    picture = document.add_picture(prov=_prov(0, 100, 200, 0))
    labels = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"]

    for index, label in enumerate(labels):
        document.add_text(
            label=DocItemLabel.TEXT,
            text=label,
            prov=_prov(0, 100 - index, 200, 99 - index),
            parent=picture,
        )

    assert _is_text_heavy_picture(picture, document) is False


def test_figure_keeps_its_ocr_text_next_to_the_label_before_it():
    # A scanned total: the label is text, the handwritten amount is a picture
    document = DoclingDocument(name="test")
    document.add_text(label=DocItemLabel.TEXT, text="Total (GBP):", prov=_prov(0, 120, 100, 110))
    picture = document.add_picture(prov=_prov(0, 100, 200, 0))
    document.add_text(
        label=DocItemLabel.TEXT, text="12,300.00", prov=_prov(0, 100, 100, 90), parent=picture
    )

    text = SelectivePictureSerializerProvider().get_serializer(document).serialize().text

    assert "Total (GBP):\n\n12,300.00\n<!-- image -->" in text
