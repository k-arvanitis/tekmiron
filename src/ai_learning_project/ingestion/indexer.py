"""Index processed documents and summaries in Qdrant."""

import argparse
import json
import logging
import re
from datetime import datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient, models
from qdrant_client.models import PointStruct
from sentence_transformers import SentenceTransformer

from ai_learning_project.config import (
    QDRANT_CHUNKS_COLLECTION,
    QDRANT_SUMMARIES_COLLECTION,
)
from ai_learning_project.db import documents
from ai_learning_project.retrieval.embeddings import (
    embed_texts,
    load_embedding_model,
)
from ai_learning_project.retrieval.vector_store import (
    create_collection,
    get_qdrant_client,
    reset_collection,
)

logger = logging.getLogger(__name__)


ISSUED_PATTERN = re.compile(
    r"(?:effective|issued?)(?:/issue)?(?: date)?:?\s+(\d{4}-\d{2}-\d{2}|\d{1,2} [A-Z][a-z]+ \d{4})",
    re.IGNORECASE,
)


TITLE_YEAR_PATTERN = re.compile(r"^#+ .*\b(20\d{2})\b", re.MULTILINE)


def find_issued_date(text: str) -> str | None:
    """When a document was issued, as YYYY-MM-DD, or YYYY if only the year is known.

    Taken from the first written effective or issue date, else the year in the first
    heading ("Information Security Policy (2025)"). These forms sort correctly as text.
    Chunks of a policy rarely mention its version, so without this the agent can only
    tell an old and a current document apart by the file name.
    # ponytail: regex for the two date formats in use; other wordings fall back to the title.
    """
    match = ISSUED_PATTERN.search(text)
    if match:
        date = match.group(1)
        if "-" in date:
            return date
        return datetime.strptime(date, "%d %B %Y").date().isoformat()  # noqa: DTZ007

    title = TITLE_YEAR_PATTERN.search(text)
    return title.group(1) if title else None


def upsert_chunks(
    client: QdrantClient,
    collection_name: str,
    document_dir: Path,
    chunks: list[dict],
    embeddings,
):
    """
    Convert enriched chunks and their matching dense embeddings into
    Qdrant points and insert or update them in the collection.

    Each point stores:
    - a deterministic UUID
    - a dense BGE vector
    - a sparse BM25 representation
    - the original enriched chunk as payload
    """
    points = []
    groups = documents.access_for(document_dir.name)

    for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
        point_id = str(uuid5(NAMESPACE_URL, f"{document_dir.name}:{i}"))

        point = PointStruct(
            id=point_id,
            vector={
                "dense": embedding.tolist(),
                "sparse": models.Document(
                    text=chunk["vector_text"], model="Qdrant/bm25"
                ),
            },
            payload={
                **chunk,
                "allowed_groups": groups,
            },
        )

        points.append(point)

    client.upsert(collection_name=collection_name, points=points)


def index_processed_document(
    document_dir: str | Path,
    model: SentenceTransformer,
    client: QdrantClient,
):
    """
    Index one processed document's enriched chunks into Qdrant.

    1. load enriched_chunks.jsonl
    2. extract vector_text from each chunk
    3. generate dense BGE embeddings
    4. upsert dense + sparse representations and chunk payloads to Qdrant
    """
    document_dir = Path(document_dir)

    if not document_dir.is_dir():
        return

    enriched_chunks_path = document_dir / "enriched_chunks.jsonl"

    if not enriched_chunks_path.exists():
        logger.warning("Enriched chunks file does not exist for %s", document_dir.name)
        return

    chunks = []

    with enriched_chunks_path.open("r", encoding="utf-8") as f:
        for line in f:
            chunk = json.loads(line)
            chunks.append(chunk)

    if not chunks:
        logger.warning("No chunks found for %s", document_dir.name)
        return

    markdown_path = document_dir / "markdown.md"
    if markdown_path.exists():
        issued = find_issued_date(markdown_path.read_text(encoding="utf-8"))
        chunks = [{**chunk, "issued": issued} for chunk in chunks]

    try:
        texts = [chunk["vector_text"] for chunk in chunks]

        embeddings = embed_texts(model, texts)

        upsert_chunks(
            client=client,
            collection_name=QDRANT_CHUNKS_COLLECTION,
            document_dir=document_dir,
            chunks=chunks,
            embeddings=embeddings,
        )
    except Exception:
        logger.exception("Failed to index chunks for %s", document_dir.name)
        return

    logger.info("Indexed %d chunks from %s", len(chunks), document_dir.name)


def upsert_summary(
    client: QdrantClient,
    document_dir: Path,
    summary: str,
    embedding,
    sheet_name: str | None = None,
):
    """
    Convert a document (or Excel sheet) summary and its embedding into a
    Qdrant point and insert or update it in the summaries collection.
    """
    key = (
        f"{document_dir.name}:{sheet_name}:summary"
        if sheet_name
        else f"{document_dir.name}:summary"
    )
    point_id = str(uuid5(NAMESPACE_URL, key))

    payload = {
        "type": "excel_summary" if sheet_name else "document_summary",
        "document_name": document_dir.name,
        # Same key as chunk payloads, so every point keeps its text in "content".
        "content": summary,
        "allowed_groups": documents.access_for(document_dir.name),
    }
    if sheet_name:
        payload["sheet_name"] = sheet_name

    point = PointStruct(
        id=point_id,
        vector={
            "dense": embedding.tolist(),
            "sparse": models.Document(text=summary, model="Qdrant/bm25"),
        },
        payload=payload,
    )

    client.upsert(collection_name=QDRANT_SUMMARIES_COLLECTION, points=[point])


def index_document_summary(
    document_dir: str | Path,
    client: QdrantClient,
    model: SentenceTransformer,
):
    """Embed and upsert one document's summary into the summaries collection."""

    document_dir = Path(document_dir)

    if not document_dir.is_dir():
        return

    summary_path = document_dir / "document_summary.json"

    if not summary_path.exists():
        logger.warning("Summary does not exist for %s", document_dir.name)
        return

    with summary_path.open("r", encoding="utf-8") as f:
        summary_data = json.load(f)
        summary = summary_data.get("content")

    if not summary:
        logger.warning("No summary found for %s", document_dir.name)
        return

    try:
        embedding = embed_texts(
            model, [summary]
        )[
            0
        ]  # for speed, consider embeddings = embed_texts(model, [article["text"] for article in articles])

        upsert_summary(
            client=client,
            document_dir=document_dir,
            summary=summary,
            embedding=embedding,
        )
    except Exception:
        logger.exception("Failed to index summary for %s", document_dir.name)
        return

    logger.info("Indexed summary from %s", document_dir.name)


def index_excel_summary(
    document_dir: str | Path,
    client: QdrantClient,
    model: SentenceTransformer,
):
    """Embed and upsert one excel's summary into the summaries collection."""
    document_dir = Path(document_dir)

    if not document_dir.is_dir():
        return

    for sheet_folder in document_dir.iterdir():
        sheet_path = sheet_folder / "metadata.json"

        if not sheet_path.exists():
            continue

        with sheet_path.open("r", encoding="utf-8") as f:
            metadata = json.load(f)

        summary = metadata.get("table_description")

        if not summary:
            logger.warning(
                "No summary found for sheet %s of %s",
                sheet_folder.name,
                document_dir.name,
            )
            continue

        try:
            embedding = embed_texts(
                model, [summary]
            )[
                0
            ]  # for speed, consider embeddings = embed_texts(model, [article["text"] for article in articles])

            upsert_summary(
                client=client,
                document_dir=document_dir,
                summary=summary,
                embedding=embedding,
                sheet_name=sheet_folder.name,
            )
        except Exception:
            logger.exception(
                "Failed to index summary for sheet %s of %s",
                sheet_folder.name,
                document_dir.name,
            )
            continue

        logger.info(
            "Indexed summary for sheet %s from %s", sheet_folder.name, document_dir.name
        )


def is_excel_dir(document_dir: Path) -> bool:
    """Excel folders hold one subfolder per sheet, each with a metadata.json."""
    return any(
        (sheet / "metadata.json").exists()
        for sheet in document_dir.iterdir()
        if sheet.is_dir()
    )


def index_document_dir(
    document_dir: str | Path,
    client: QdrantClient,
    model: SentenceTransformer,
):
    """Index a processed folder: sheet summaries for Excel, summary + chunks otherwise."""
    document_dir = Path(document_dir)

    if not document_dir.is_dir():
        return

    if is_excel_dir(document_dir):
        index_excel_summary(document_dir, client=client, model=model)
    else:
        index_document_summary(document_dir, client=client, model=model)
        index_processed_document(document_dir, client=client, model=model)


def main():
    """
    Command-line entry point for indexing processed documents into Qdrant.

    Supports optionally deleting and recreating the collection before indexing.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Generate and upsert embeddings into vector store"
    )

    parser.add_argument(
        "processed_docs_folder",
        type=str,
        help="Path to the processed documents folder",
    )

    parser.add_argument(
        "--recreate_collection",
        action="store_true",
        help="Delete and recreate the collection before indexing",
    )
    args = parser.parse_args()

    model = load_embedding_model()

    client = get_qdrant_client()

    for collection in (QDRANT_CHUNKS_COLLECTION, QDRANT_SUMMARIES_COLLECTION):
        if args.recreate_collection:
            reset_collection(client, collection)
        elif not client.collection_exists(collection):
            create_collection(client, collection)

    for document_dir in Path(args.processed_docs_folder).iterdir():
        index_document_dir(document_dir, client=client, model=model)


if __name__ == "__main__":
    main()
