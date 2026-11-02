"""
Generate document summaries and contextual text for retrieved chunks.

Second stage of the ingestion pipeline, after ``ocr.py``. Per document, it
first summarizes the full markdown into a short document-level context,
then walks the raw chunks and attaches that context (plus any figure
descriptions) to each one via an LLM call, producing the enriched chunks
that get embedded/indexed downstream. The CLI entry point runs this over
every document in a processed-docs folder, not just one.

Requires ``ocr.py`` (``ingest_pdf``) to have already run for a document, so
that its document folder contains:
    - ``markdown.md`` (used by ``generate_document_summary``)
    - ``raw_chunks.jsonl`` (used by ``enrich_document_chunks``)
    - ``figures/figures.jsonl``, if the document has figures (used by
      ``load_figure_registry``)

Exports:
    - ``generate_document_summary``: summarize one document's markdown into
      ``document_summary.json``.
    - ``enrich_document_chunks``: enrich one document's raw chunks into
      ``enriched_chunks.jsonl``, using the document summary above.
    - ``enrich_folder_chunks``: run ``enrich_document_chunks`` over every
      document subfolder of a processed-docs folder (default
      ``data/processed``), skipping any not yet ready.
    - ``main``: CLI entry point for ``enrich_folder_chunks``.
"""

import logging
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import dotenv
from openai import APIError, OpenAI

from ai_learning_project.config import (
    CONTEXTUAL_ENRICHMENT_MODEL,
    DOCUMENT_SUMMARY_MODEL,
    ENRICHMENT_MAX_DOCUMENT_CHARS,
    ENRICHMENT_MAX_WORKERS,
    OPENROUTER_BASE_URL,
    OPENROUTER_MAX_RETRIES,
    OPENROUTER_TIMEOUT,
    PROCESSED_DIR,
)
from ai_learning_project.prompts import (
    CHUNK_CONTEXTUAL_ENRICHMENT_PROMPT,
    DOCUMENT_SUMMARY_PROMPT,
)

dotenv.load_dotenv()

logger = logging.getLogger(__name__)

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

if not OPENROUTER_API_KEY:
    raise OSError("OPENAI_API_KEY is not set. Add it to .env")

client = OpenAI(
    base_url=OPENROUTER_BASE_URL,
    api_key=OPENROUTER_API_KEY,
    max_retries=OPENROUTER_MAX_RETRIES,
    timeout=OPENROUTER_TIMEOUT,
)

# TODO: handle cases where input doc doesnt fit to context window.


def generate_document_summary(document_dir: str | Path) -> Path:
    """Generate and save a documents summary using an LLM."""
    markdown_path = document_dir / "markdown.md"

    document = markdown_path.read_text(encoding="utf-8")

    if len(document) > ENRICHMENT_MAX_DOCUMENT_CHARS:
        logger.warning(
            "%s is %d chars, truncating to %d before summarizing",
            markdown_path,
            len(document),
            ENRICHMENT_MAX_DOCUMENT_CHARS,
        )
        document = document[:ENRICHMENT_MAX_DOCUMENT_CHARS]

    prompt = DOCUMENT_SUMMARY_PROMPT.format(document=document)

    try:
        completion = client.chat.completions.create(
            model=DOCUMENT_SUMMARY_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
    except APIError:
        logger.exception("Summary generation failed for %s", document_dir)
        raise

    summary = completion.choices[0].message.content

    if summary is None:
        logger.error("Empty summary from LLM for %s", document_dir)
        raise ValueError(f"Empty summary from LLM for {document_dir}")

    document_dir = Path(document_dir)
    doc_id = document_dir.name

    summary_data = {
        "document_id": doc_id,
        "chunk_type": "document_summary",
        "content": summary,
    }

    summary_path = document_dir / "document_summary.json"

    with summary_path.open("w", encoding="utf-8") as f:
        json.dump(summary_data, f, ensure_ascii=False, indent=2)

    logger.info("Summary saved to %s", summary_path)

    return summary_path


def generate_chunk_enrichment(doc_context: str, chunk_content: str) -> str:
    """Generate short contextual context for a chunk using its document summary."""

    try:
        completion = client.chat.completions.create(
            model=CONTEXTUAL_ENRICHMENT_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": CHUNK_CONTEXTUAL_ENRICHMENT_PROMPT.format(
                        doc_context=doc_context, chunk_content=chunk_content
                    ),
                }
            ],
        )
    except APIError:
        logger.exception("Chunk enrichment generation failed")
        raise

    chunk_context = completion.choices[0].message.content
    if chunk_context is None:
        logger.error("Empty chunk enrichment from LLM")
        raise ValueError("Empty chunk enrichment from LLM")

    return chunk_context


def load_figure_registry(
    document_dir: Path,
) -> dict[str, dict]:
    """Load a document's figure metadata, keyed by picture reference."""

    figures_path = document_dir / "figures" / "figures.jsonl"

    if not figures_path.exists():
        return {}

    registry = {}

    with figures_path.open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue

            figure = json.loads(line)
            picture_ref = figure.get("picture_ref")

            if picture_ref:
                registry[picture_ref] = figure

    return registry


def find_chunk_picture_refs(
    chunk: dict,
) -> list[str]:
    """Extract picture reference IDs referenced by a chunk."""

    picture_refs = []

    for item in chunk.get("meta", {}).get("doc_items", []):
        if item.get("label") != "picture":
            continue

        picture_ref = item.get("self_ref")

        if picture_ref and picture_ref not in picture_refs:
            picture_refs.append(picture_ref)

    return picture_refs


def build_figure_prefix(figures: list[dict]) -> str:
    """
    Build a human-readable text block describing a chunk's figures.

    Renders each figure's ID, reference, document, page, and caption
    (fields included only when present) as newline-joined text, for use
    as a prefix on the chunk's retrieval content.

    Args:
        figures: Resolved figure metadata dicts (e.g. from
            ``figure_registry``), each expected to carry its own
            ``picture_ref``.

    Returns:
        Newline-joined description text, or ``""`` if ``figures`` is empty.
    """
    lines = []

    for figure in figures:
        lines.append(f"Figure: {figure['figure_id']}")
        lines.append(f"Picture reference: {figure['picture_ref']}")

        if figure.get("document"):
            lines.append(f"Document: {figure['document']}")

        if figure.get("page") is not None:
            lines.append(f"Page: {figure['page']}")

        if figure.get("caption"):
            lines.append(f"Caption: {figure['caption']}")

    return "\n".join(lines)


def enrich_document_chunks(document_dir: str | Path):

    document_dir = Path(document_dir)

    chunks_path = document_dir / "raw_chunks.jsonl"
    summary_path = document_dir / "document_summary.json"
    enriched_chunks_path = document_dir / "enriched_chunks.jsonl"

    with summary_path.open("r", encoding="utf-8") as f:
        summary_data = json.load(f)

    doc_context = summary_data["content"]

    figure_registry = load_figure_registry(document_dir)

    def enrich_one(chunk: dict) -> dict:
        chunk_content = chunk["text"]

        picture_refs = find_chunk_picture_refs(chunk)
        figures = [
            figure_registry[picture_ref]
            for picture_ref in picture_refs
            if picture_ref in figure_registry
        ]

        figure_prefix = build_figure_prefix(figures)
        figure_ids = list(dict.fromkeys(
            figure["figure_id"] for figure in figures))

        retrieval_content = (
            f"{figure_prefix}\n\n{chunk_content}" if figure_prefix else chunk_content
        )

        chunk_context = generate_chunk_enrichment(
            doc_context, retrieval_content)

        title = Path(chunk["meta"]["origin"]["filename"]
                     ).stem.replace("_", " ")

        vector_text = f"DOCUMENT: {title}\n\nCONTEXT: {chunk_context}\n\nCONTENT: \n{retrieval_content}"

        return {
            "content": retrieval_content,
            "context": chunk_context,
            "vector_text": vector_text,
            # These top-level fields are intentionally easy to filter and
            # inspect in Qdrant; the original Docling metadata remains below.
            "content_kinds": (["text", "figure"] if figures else ["text"]),
            "has_figure": bool(figures),
            "figure_ids": figure_ids,
            "picture_refs": picture_refs,
            "meta": chunk["meta"],
        }

    with chunks_path.open("r", encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]

    enriched_chunk_count = 0

    with (
        ThreadPoolExecutor(max_workers=ENRICHMENT_MAX_WORKERS) as pool,
        enriched_chunks_path.open("w", encoding="utf-8") as output_file,
    ):
        for enriched_chunk in pool.map(enrich_one, chunks):
            json.dump(enriched_chunk, output_file, ensure_ascii=False)
            output_file.write("\n")
            enriched_chunk_count += 1

    logger.info("Enriched %d chunks of doc %s",
                enriched_chunk_count, document_dir)


def enrich_folder_chunks(
    processed_docs_folder: str | Path = PROCESSED_DIR,
    override: bool = False,
):
    """Run chunk enrichment over every ready document in a folder.

    Iterates immediate subdirectories of ``processed_docs_folder`` and
    calls ``enrich_document_chunks`` on each one that has both
    ``raw_chunks.jsonl`` and ``document_summary.json``; folders missing
    either file are skipped with a printed message, and processing
    continues with the next folder.

    Args:
        processed_docs_folder: Directory containing one subfolder per
            processed document. Defaults to the project's ``data/processed``.
    """

    processed_docs_folder = Path(processed_docs_folder)

    for document_dir in processed_docs_folder.iterdir():
        if not document_dir.is_dir():
            continue

        chunks_path = document_dir / "raw_chunks.jsonl"
        summary_path = document_dir / "document_summary.json"
        enriched_chunks_path = document_dir / "enriched_chunks.jsonl"

        # Skip folder without chunks
        if not chunks_path.is_file():
            logger.warning(
                "Skipping %s: raw_chunks.json is missing", document_dir)
            continue

        # Skip folders without doc summary
        if not summary_path.is_file():
            logger.warning(
                "Skipping %s: document_summary.json is missing", document_dir
            )
            continue

        if enriched_chunks_path.is_file() and not override:
            logger.info("skipping already enriched %s", document_dir)
            continue

        try:
            enrich_document_chunks(document_dir)
        except (APIError, ValueError):
            logger.exception("Failed to enrich %s", document_dir)
            continue


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Enrich a documents chunks with context"
    )

    parser.add_argument(
        "processed_docs_folder",
        type=str,
        help="Path to the processed documents folder",
    )

    parser.add_argument(
        "--override",
        action="store_true",
        help="Re-enrich documents that already have enriched_chunks.jsonl",
    )

    args = parser.parse_args()

    enrich_folder_chunks(args.processed_docs_folder, override=args.override)


if __name__ == "__main__":
    main()
