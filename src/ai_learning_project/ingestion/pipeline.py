"""Coordinate folder-level document extraction and summary generation."""

import argparse
import logging
from pathlib import Path

from ai_learning_project.config import PROCESSED_DIR
from ai_learning_project.ingestion.enrichment import (
    enrich_document_chunks,
    generate_document_summary,
)
from ai_learning_project.ingestion.excel import ingest_excel
from ai_learning_project.ingestion.indexer import (
    index_document_summary,
    index_processed_document,
)
from ai_learning_project.ingestion.ocr import ingest_pdf
from ai_learning_project.retrieval.embeddings import load_embedding_model
from ai_learning_project.retrieval.vector_store import get_qdrant_client

logger = logging.getLogger(__name__)


def process_folder(
    model,
    client,
    input_dir: str = "data/raw",
    output_dir: str | Path = PROCESSED_DIR,
    override: bool = False,
):
    """
    Run the full ingestion pipeline (OCR, summary, enrichment) over every
    PDF in a folder, skipping documents already fully enriched.
    """
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)

    processed_document_count = 0

    # Loop through every item inside the input category
    for input_path in input_dir.iterdir():
        # Skip everything that is not a file or a pdf
        # if not input_path.is_file() or input_path.suffix.lower() != ".pdf":
        #     continue

        if not input_path.is_file():
            continue

        if input_path.suffix.lower() in (".xlsx", ".xls", ".csv"):
            document_dir = output_dir / input_path.stem
            if document_dir.exists() and not override:
                logger.info("Skipping already processed: %s", input_path.name)
                continue

            try:
                document_dir = ingest_excel(
                    excel_path=input_path, output_dir=output_dir
                )
            except Exception:
                logger.exception("Failed to process %s", input_path.name)
                continue

            processed_document_count += 1

        if input_path.suffix.lower() in (".docx", ".doc", ".pdf", ".ppt", ".pptx"):
            # Expected enriched chunks artifact

            expected_enriched_chunks_path = (
                output_dir / input_path.stem / "enriched_chunks.jsonl"
            )

            # Skip already processed docs
            if expected_enriched_chunks_path.exists() and not override:
                logger.info("Skipping already processed: %s", input_path.name)
                continue

            # process each valid pdf
            try:
                document_dir = ingest_pdf(input_path, output_dir=output_dir)
                logger.info("Parsed and chunked: %s", document_dir)

                summary_path = generate_document_summary(document_dir)
                logger.info("Summarized: %s", summary_path)

                enrich_document_chunks(document_dir)
                logger.info("Enriched: %s", document_dir)
            except Exception:
                logger.exception("Failed to process %s", input_path.name)
                continue

            index_document_summary(
                document_dir=document_dir,
                client=client,
                model=model,
            )

            index_processed_document(
                document_dir=document_dir,
                client=client,
                model=model,
            )
            processed_document_count += 1

    logger.info("Successfully processed %d files", processed_document_count)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Ingest PDFs of a folder, extract thier content, generate chunks and metadata, and create document summary."
    )

    parser.add_argument("input", type=str, help="Path to the input PDFs folder.")

    parser.add_argument(
        "--output",
        type=str,
        required=False,
        help="Path to the output PDFs folder. data/processed by default.",
        default=str(PROCESSED_DIR),
    )

    parser.add_argument(
        "--override",
        action="store_true",
        help="Override already processed documents.",
    )

    args = parser.parse_args()

    model = load_embedding_model()
    client = get_qdrant_client()

    process_folder(
        model,
        client,
        args.input,
        output_dir=args.output,
        override=args.override,
    )


if __name__ == "__main__":
    main()
