from pathlib import Path

import numpy as np

from ai_learning_project.ingestion.indexer import (
    find_issued_date,
    upsert_chunks,
    upsert_summary,
)


class _FakeClient:
    def __init__(self):
        self.calls = []

    def upsert(self, collection_name, points):
        self.calls.append((collection_name, points))


def test_upsert_chunks_builds_one_point_per_chunk_with_dense_and_sparse_vectors():
    client = _FakeClient()
    chunks = [
        {"vector_text": "first chunk text", "content": "first"},
        {"vector_text": "second chunk text", "content": "second"},
    ]
    embeddings = [np.array([0.1, 0.2]), np.array([0.3, 0.4])]

    upsert_chunks(
        client=client,
        collection_name="chunks",
        document_dir=Path("some_doc"),
        chunks=chunks,
        embeddings=embeddings,
    )

    [(collection_name, points)] = client.calls
    assert collection_name == "chunks"
    assert len(points) == 2
    assert points[0].vector["dense"] == [0.1, 0.2]
    assert points[0].payload == chunks[0]


def test_upsert_chunks_point_ids_are_deterministic_per_document_and_index():
    client = _FakeClient()
    chunks = [{"vector_text": "text", "content": "c"}]
    embeddings = [np.array([0.1])]

    upsert_chunks(
        client=client,
        collection_name="chunks",
        document_dir=Path("doc_a"),
        chunks=chunks,
        embeddings=embeddings,
    )
    upsert_chunks(
        client=client,
        collection_name="chunks",
        document_dir=Path("doc_a"),
        chunks=chunks,
        embeddings=embeddings,
    )

    (_, first_points), (_, second_points) = client.calls
    assert first_points[0].id == second_points[0].id


def test_upsert_summary_builds_one_point_with_summary_payload():
    client = _FakeClient()
    embedding = np.array([0.5, 0.6])

    upsert_summary(
        client=client,
        document_dir=Path("some_doc"),
        summary="a short summary",
        embedding=embedding,
    )

    [(_collection_name, points)] = client.calls
    assert len(points) == 1
    point = points[0]
    assert point.vector["dense"] == [0.5, 0.6]
    assert point.payload == {
        "type": "document_summary",
        "document_name": "some_doc",
        "content": "a short summary",
    }


def test_find_issued_date_reads_the_formats_in_use():
    assert find_issued_date("2026-001 | Effective/Issue date: 2026-01-01 | x") == "2026-01-01"
    assert find_issued_date("This policy is effective 1 January 2026.") == "2026-01-01"
    assert find_issued_date("## Security Policy (2025)\n\nBody text.") == "2025"
    assert find_issued_date("## Effective 1 March 2026 (2025)") == "2026-03-01"  # date wins
    assert find_issued_date("Revenue grew in 2026.") is None  # not a heading
