"""Convert PDFs into structured text, figure records, and retrieval chunks.

Docling performs layout detection and text extraction. Figures that contain
useful visual information are retained as images and described by a remote VLM;
prose-heavy regions are serialized as text instead of duplicate images.
"""

import argparse
import json
import logging
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import dotenv
from docling.backend.docling_parse_v4_backend import DoclingParseV4DocumentBackend
from docling.chunking import HybridChunker
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (
    PdfPipelineOptions,
    PictureDescriptionApiOptions,
)
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.transforms.chunker.hierarchical_chunker import (
    ChunkingDocSerializer,
    ChunkingSerializerProvider,
)
from docling_core.transforms.chunker.tokenizer.huggingface import (
    HuggingFaceTokenizer,
)
from docling_core.transforms.serializer.base import (
    BaseDocSerializer,
    SerializationResult,
)
from docling_core.transforms.serializer.common import create_ser_result
from docling_core.transforms.serializer.markdown import (
    MarkdownDocSerializer,
    MarkdownParams,
    MarkdownPictureSerializer,
    MarkdownTextSerializer,
)
from docling_core.types.doc import (
    DoclingDocument,
    PictureItem,
    TextItem,
)
from docling_core.types.doc.document import ContentLayer

from tekmiron.config import (
    EMBEDDING_MODEL_NAME,
    OPENROUTER_BASE_URL,
    PROCESSED_DIR,
    VLM_MODEL,
)
from tekmiron.ingestion.schemas import FigureMetadata
from tekmiron.prompts import VLM_MODEL_PROMPT

dotenv.load_dotenv()

logger = logging.getLogger(__name__)

MINIMUM_HORIZONTAL_OVERLAP_RATIO = 0.50

# Thresholds tuning the prose-vs-figure heuristic in _is_text_heavy_picture.
SHORT_BLOCK_MAX_WORDS = 4
FRAGMENTED_MIN_BLOCK_COUNT = 10
FRAGMENTED_SHORT_BLOCK_RATIO = 0.70
PROSE_BLOCK_MIN_WORDS = 15
TEXT_HEAVY_MIN_TOTAL_CHARACTERS = 300
TEXT_HEAVY_MIN_PROSE_CHARACTERS = 250
TEXT_HEAVY_MIN_PROSE_RATIO = 0.70


def _build_document_metadata(input_path: Path) -> dict:
    """Collect filename, size, and modification-time metadata for a source document."""

    metadata = {
        "doc_id": input_path.stem,
        "source_filename": input_path.name,
        "source_suffix": input_path.suffix.lower(),
        "processed_at": datetime.now(UTC).isoformat(),
        "file_modified_at": datetime.fromtimestamp(
            input_path.stat().st_mtime, tz=UTC
        ).isoformat(),
    }

    return metadata


def _get_picture_text_items(
    picture: PictureItem,
    document: DoclingDocument,
) -> list[TextItem]:
    """Resolve the text nodes that Docling grouped inside a picture."""
    text_items = []

    # Docling stores relationships as references rather than nested objects.
    # Resolve them against the document before inspecting their content.
    for child_reference in picture.children:
        child = child_reference.resolve(document)

        if isinstance(child, TextItem) and child.text.strip():
            text_items.append(child)

    return text_items


def _get_picture_caption(
    picture: PictureItem,
    document: DoclingDocument,
) -> str | None:
    """Return the normalized author-provided caption for a picture."""
    caption_parts = []

    for caption_reference in picture.captions:
        caption = caption_reference.resolve(document)

        if isinstance(caption, TextItem) and caption.text.strip():
            caption_parts.append(re.sub(r"\s+", " ", caption.text).strip())

    return " ".join(caption_parts) or None


def _get_picture_description(
    picture: PictureItem,
) -> str | None:
    """Return the VLM description attached by Docling, when available."""
    if picture.meta is None or picture.meta.description is None:
        return None

    return picture.meta.description.text.strip() or None


def _is_text_heavy_picture(
    picture: PictureItem,
    document: DoclingDocument,
) -> bool:
    """Distinguish prose captured as a picture from a real visual figure.

    A prose-heavy picture should be emitted as selectable text. A chart or
    diagram should remain an image and use its VLM description for retrieval.
    """
    text_items = _get_picture_text_items(
        picture,
        document,
    )

    blocks = [re.sub(r"\s+", " ", item.text).strip() for item in text_items]

    if not blocks:
        return False

    word_counts = [len(block.split()) for block in blocks]

    short_block_count = sum(
        word_count <= SHORT_BLOCK_MAX_WORDS for word_count in word_counts
    )

    short_block_ratio = short_block_count / len(blocks)

    # Charts and diagrams often contain many short axis, node, or token labels.
    # This check takes precedence over total character count so a dense chart is
    # not mistaken for a screenshot of prose.
    is_fragmented = (
        len(blocks) >= FRAGMENTED_MIN_BLOCK_COUNT
        and short_block_ratio >= FRAGMENTED_SHORT_BLOCK_RATIO
    )

    if is_fragmented:
        return False

    total_characters = sum(len(block) for block in blocks)

    prose_blocks = [
        block
        for block, word_count in zip(
            blocks,
            word_counts,
        )
        if word_count >= PROSE_BLOCK_MIN_WORDS
    ]

    prose_characters = sum(len(block) for block in prose_blocks)

    prose_ratio = prose_characters / total_characters if total_characters else 0

    # Require both a meaningful amount of text and a high proportion of
    # sentence-like blocks. The conservative thresholds favor keeping uncertain
    # cases as figures rather than discarding useful visual structure.
    return (
        total_characters >= TEXT_HEAVY_MIN_TOTAL_CHARACTERS
        and prose_characters >= TEXT_HEAVY_MIN_PROSE_CHARACTERS
        and prose_ratio >= TEXT_HEAVY_MIN_PROSE_RATIO
    )


def _normalize_extracted_text(text: str) -> str:
    """Normalize extracted text before checking for duplicate labels."""
    return re.sub(r"\s+", " ", text).strip().casefold()


def _items_are_spatially_close(
    text_item: TextItem,
    picture: PictureItem,
    maximum_gap: float = 72,
) -> bool:
    """Return whether a text item is horizontally aligned with a nearby picture.

    Bounding boxes use PDF points. A 72-point gap therefore corresponds to
    roughly one inch on the page.
    """
    if not text_item.prov or not picture.prov:
        return False

    text_prov = text_item.prov[0]
    picture_prov = picture.prov[0]

    if text_prov.page_no != picture_prov.page_no:
        return False

    text_box = text_prov.bbox
    picture_box = picture_prov.bbox
    # Text may sit just above a figure instead of overlapping its bounding box.
    # Horizontal alignment plus a small vertical gap captures that case.
    horizontal_overlap = max(
        0,
        min(text_box.r, picture_box.r) - max(text_box.l, picture_box.l),
    )
    minimum_width = min(text_box.width, picture_box.width)

    if minimum_width == 0:
        return False

    vertical_overlap = min(text_box.t, picture_box.t) - max(text_box.b, picture_box.b)

    return (
        horizontal_overlap / minimum_width >= MINIMUM_HORIZONTAL_OVERLAP_RATIO
        and vertical_overlap >= -maximum_gap
    )


def _is_duplicate_picture_label(
    item: TextItem,
    document: DoclingDocument,
) -> bool:
    """Identify short standalone labels repeated inside a nearby picture."""
    normalized_item_text = _normalize_extracted_text(item.text)

    if not normalized_item_text:
        return False

    # Restrict removal to labels so ordinary prose is always preserved, even if
    # Docling associates it with a nearby figure.
    if len(normalized_item_text.split()) > 8:
        return False

    # Children of a PictureItem are the original in-figure text, not duplicate
    # top-level text, and must remain available to the picture heuristics.
    if item.parent is not None:
        parent = item.parent.resolve(document)

        if isinstance(parent, PictureItem):
            return False

    # Require three independent signals: the same page, spatial proximity, and
    # an exact normalized match within the picture's own extracted text.
    for picture in document.pictures:
        if not _items_are_spatially_close(item, picture):
            continue

        picture_text = _normalize_extracted_text(
            " ".join(
                child.text
                for child in _get_picture_text_items(
                    picture,
                    document,
                )
            )
        )

        if normalized_item_text in picture_text:
            return True

    return False


class SelectiveTextSerializer(MarkdownTextSerializer):
    """
    Serialize text, dropping short labels already duplicated inside a nearby picture.

    Prevent a caption from appearing twice in the output:
    once as standalone text, once inside its picture.
    """

    def serialize(
        self,
        *,
        item: TextItem,
        doc_serializer: BaseDocSerializer,
        doc: DoclingDocument,
        **kwargs: Any,
    ) -> SerializationResult:
        if _is_duplicate_picture_label(item, doc):
            # Suppress the duplicate only in serialized Markdown/chunks. The
            # original item remains intact in document.json for inspection.
            return create_ser_result(
                text="",
                span_source=item,
            )

        return super().serialize(
            item=item,
            doc_serializer=doc_serializer,
            doc=doc,
            **kwargs,
        )


class SelectivePictureSerializer(MarkdownPictureSerializer):
    """
    Serialize a picture using its VLM-generated description, falling back to plain text.

    Keep real figures as images with their VLM description appended
    for search; replace misclassified text-as-image pictures with their
    plain extracted text.
    """

    def serialize(
        self,
        *,
        item: PictureItem,
        doc_serializer: BaseDocSerializer,
        doc: DoclingDocument,
        **kwargs: Any,
    ) -> SerializationResult:
        if not _is_text_heavy_picture(item, doc):
            # Real visuals retain Docling's image placeholder. Their VLM text is
            # appended at the same document position so it can be embedded and
            # retrieved alongside the surrounding section.
            picture_result = super().serialize(
                item=item,
                doc_serializer=doc_serializer,
                doc=doc,
                **kwargs,
            )

            # Text Docling read inside the picture (e.g. a circled handwritten total)
            # goes before the placeholder. Before, it was dropped, so a label and its
            # value ("Total (GBP):" ... "12,300.00") ended up far apart in the chunk
            # and quotes joining them failed the citation check.
            ocr_results = [
                create_ser_result(
                    text=re.sub(r"\s+", " ", child.text).strip(),
                    span_source=child,
                )
                for child in _get_picture_text_items(item, doc)
            ]
            if ocr_results:
                picture_result = create_ser_result(
                    text="\n".join(r.text for r in ocr_results) + f"\n{picture_result.text}",
                    span_source=[*ocr_results, picture_result],
                )

            if item.meta is None or item.meta.description is None:
                return picture_result

            # No "Visual description:" label: the placeholder above already marks the
            # figure, and the VLM prompt is told to start with the subject ("A bar chart ...").
            description_result = create_ser_result(
                text=item.meta.description.text or "",
                span_source=item,
            )

            return create_ser_result(
                text=(f"{picture_result.text}\n\n{description_result.text}"),
                span_source=[
                    # Combining the source spans preserves provenance for the
                    # image placeholder and its generated description.
                    picture_result,
                    description_result,
                ],
            )

        # A text-heavy picture is a layout artifact rather than useful visual
        # content. Serialize its child text and omit the image placeholder.
        child_results = [
            create_ser_result(
                text=re.sub(r"\s+", " ", child.text).strip(),
                span_source=child,
            )
            for child in _get_picture_text_items(item, doc)
        ]

        combined_text = "\n\n".join(result.text for result in child_results)

        return create_ser_result(
            text=combined_text,
            span_source=child_results,
        )


class SelectivePictureSerializerProvider(ChunkingSerializerProvider):
    """Apply the same selective serializers when HybridChunker builds text."""

    def get_serializer(self, doc):
        return ChunkingDocSerializer(
            doc=doc,
            text_serializer=SelectiveTextSerializer(),
            picture_serializer=SelectivePictureSerializer(),
            params=MarkdownParams(
                traverse_pictures=False,
                image_placeholder="<!-- image -->",
                blocked_meta_names={"description"},
                # Docling's default only walks ContentLayer.BODY, silently dropping
                # page headers/footers. Some source docs (e.g. policy PDFs) put real,
                # unique facts there (effective date, version, doc ref) that appear
                # nowhere else in the body. Including FURNITURE keeps that content.
                # Trade-off: on multi-page docs this repeats the same header/footer
                # text once per page, adding boilerplate noise to every chunk set.
                layers={ContentLayer.BODY, ContentLayer.FURNITURE},
            ),
        )


def write_raw_chunks(document: DoclingDocument, document_dir: Path) -> int:
    """Chunk a parsed document and save the chunks as raw_chunks.jsonl."""

    # The current BGE-small model accepts 512 tokens. Raw chunks are capped at
    # 320 to reserve space for figure prefixes and contextual enrichment added
    # later. Re-evaluate this budget if the embedding model changes.
    chunker = HybridChunker(
        tokenizer=HuggingFaceTokenizer.from_pretrained(
            EMBEDDING_MODEL_NAME,
            max_tokens=320,
        ),
        serializer_provider=SelectivePictureSerializerProvider(),
    )

    chunks = list(chunker.chunk(document))

    chunks_path = document_dir / "raw_chunks.jsonl"

    with chunks_path.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk.model_dump(), ensure_ascii=False) + "\n")

    logger.info("Saved chunks to %s", chunks_path)

    return len(chunks)


def rechunk_document_dir(document_dir: str | Path) -> int:
    """Re-chunk an already ingested document from its saved document.json.

    Skips the PDF conversion and the VLM calls, so the stored figure
    descriptions stay exactly as they were. Use it after changing how chunks
    are built.
    """
    document_dir = Path(document_dir)

    document = DoclingDocument.model_validate(
        json.loads((document_dir / "document.json").read_text(encoding="utf-8"))
    )

    return write_raw_chunks(document, document_dir)


def to_markdown(document: DoclingDocument, page_no: int | None = None) -> str:
    """Markdown of the whole document, or of one page (OCR text of pictures included)."""
    serializer = MarkdownDocSerializer(
        doc=document,
        text_serializer=SelectiveTextSerializer(),
        picture_serializer=SelectivePictureSerializer(),
        params=MarkdownParams(
            traverse_pictures=False,
            image_placeholder="<!-- image -->",
            # See SelectivePictureSerializerProvider.get_serializer for why we
            # include FURNITURE (headers/footers) here too.
            layers={ContentLayer.BODY, ContentLayer.FURNITURE},
            pages={page_no} if page_no else None,
        ),
    )
    return serializer.serialize().text


def ingest_pdf(
    input_path: str | Path,
    output_dir: str | Path = PROCESSED_DIR,  # Override?
) -> Path:
    """Parse a PDF and write its markdown, figures, and retrieval chunks to disk."""

    input_path = Path(input_path)
    output_dir = Path(output_dir)

    logger.info("Starting ingestion: %s", input_path)
    start = time.monotonic()

    # The API VLM enrichment runs during Docling conversion. Descriptions are saved
    # on PictureItem.meta and later reused by both serializers and figure export.
    pipeline_options = PdfPipelineOptions()

    picture_description_options = PictureDescriptionApiOptions(
        url=f"{OPENROUTER_BASE_URL}/chat/completions",
        headers={
            "Authorization": (f"Bearer {os.environ['OPENROUTER_API_KEY']}"),
            "X-OpenRouter-Title": "tekmiron",
        },
        params={
            "model": VLM_MODEL,
            "temperature": 0,
            # The prompt targets about 500 tokens; the larger hard limit avoids
            # cutting a valid description off in the middle of a sentence.
            "max_completion_tokens": 1200,
        },
        prompt=(VLM_MODEL_PROMPT),
        # Describe small but meaningful diagrams as well as full-page figures.
        # Raising this value reduces remote API calls but may miss small visuals.
        picture_area_threshold=0.01,
        timeout=90,
    )

    # Docling requires explicit opt-in before calling an external VLM endpoint.
    pipeline_options.enable_remote_services = True
    pipeline_options.do_picture_description = True
    pipeline_options.picture_description_options = picture_description_options

    # Render at 2x resolution so small labels remain legible to the VLM and in
    # exported figure images. Page images are also required by picture cropping.
    pipeline_options.images_scale = 2.0
    pipeline_options.generate_page_images = True
    pipeline_options.generate_picture_images = True

    converter = DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_options=pipeline_options,
                # Pdfium preserves vector-backed text and produced cleaner
                # figure crops for PDFs such as the Attention paper.
                backend=DoclingParseV4DocumentBackend,
            )
        }
    )

    # Parse document
    try:
        result = converter.convert(input_path)
    except Exception:
        logger.exception("Failed to convert %s", input_path)
        raise

    document = result.document

    # Build output folder
    document_dir = output_dir / Path(input_path.stem)
    document_dir.mkdir(parents=True, exist_ok=True)

    # Create folder for extracted figures
    figures_dir = document_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    # Prevent stale numbered images when a later run detects fewer figures.
    for old_figure_path in figures_dir.glob("figure_*.png"):
        old_figure_path.unlink()

    # Build and save doc metadata
    metadata = _build_document_metadata(input_path)
    metadata_path = document_dir / "metadata.json"

    with metadata_path.open("w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)

    logger.info("Metadata saved to %s", metadata_path)

    # Save markdown
    markdown_path = document_dir / "markdown.md"
    markdown = to_markdown(document)
    markdown_path.write_text(markdown, encoding="utf-8")

    logger.info("Markdown saved to: %s", markdown_path)

    # document.json is the canonical lossless Docling output. Markdown and
    # figures.jsonl are smaller derived views intended for retrieval and display.

    document_json_path = document_dir / "document.json"
    document.save_as_json(document_json_path)

    logger.info("Full docling document saved to: %s", document_json_path)

    # Save detected figures
    figures_metadata = []

    picture_counter = 0

    # Find every real (non-text-geacy) picture in the document,
    # save it as PNG on disk and record metadata.
    for element, _level in document.iterate_items():
        if not isinstance(element, PictureItem):
            continue

        # Prose-heavy regions already exist as searchable text; exporting them
        # again as images would duplicate the same information.
        if _is_text_heavy_picture(element, document):
            logger.info(
                "Skipping image export for text-heavy picture: %s", element.self_ref
            )

            continue

        picture_counter += 1
        figure_id = f"figure_{picture_counter:03d}"
        figure_path = figures_dir / f"{figure_id}.png"

        image = element.get_image(document)

        if image is None:
            logger.warning(
                "No image could be generated for picture %s", element.self_ref
            )
            continue

        image.save(figure_path, "PNG")

        page_number = element.prov[0].page_no if element.prov else None

        # picture_ref is Docling's stable link between figure records and chunk
        # metadata. figure_id is the readable identifier for exported files/UI.
        figure_metadata = FigureMetadata(
            figure_id=figure_id,
            picture_ref=element.self_ref,
            document=input_path.name,
            page=page_number,
            image_path=str(figure_path),
            caption=_get_picture_caption(
                element,
                document,
            ),
            description=_get_picture_description(element),
        )

        figures_metadata.append(figure_metadata)

        logger.info("Figure saved to: %s", figure_path)

    figures_metadata_path = figures_dir / "figures.jsonl"

    with figures_metadata_path.open("w", encoding="utf-8") as f:
        for figure in figures_metadata:
            f.write(figure.model_dump_json() + "\n")

    chunk_count = write_raw_chunks(document, document_dir)

    logger.info(
        "Ingested %s: %d figures exported, %d chunks produced",
        input_path.name,
        len(figures_metadata),
        chunk_count,
    )

    elapsed = time.monotonic() - start
    logger.info("Finished ingestion: %s (%.1fs)", input_path, elapsed)
    return document_dir


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,  # logging.DEBUG
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser()
    parser.add_argument("input_path")  # input path of folder or of doc???
    parser.add_argument("--output-dir", default=str(PROCESSED_DIR))
    args = parser.parse_args()
    ingest_pdf(input_path=args.input_path, output_dir=args.output_dir)


if __name__ == "__main__":
    main()
