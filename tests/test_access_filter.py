import sys
from types import SimpleNamespace
from unittest.mock import patch

from qdrant_client import models


def _retriever():
    """retriever.py loads models on import; stub them."""
    stubs = {
        "ai_learning_project.retrieval.embeddings": SimpleNamespace(
            embed_texts=None, load_embedding_model=lambda: None
        ),
        "ai_learning_project.retrieval.rerank": SimpleNamespace(
            load_reranker=lambda: None, rerank=None
        ),
        "ai_learning_project.retrieval.vector_store": SimpleNamespace(
            get_qdrant_client=lambda: None
        ),
    }
    with patch.dict(sys.modules, stubs):
        sys.modules.pop("ai_learning_project.retrieval.retriever", None)
        from ai_learning_project.retrieval import retriever
    return retriever


def test_filter_matches_any_of_the_users_groups():
    f = _retriever()._filter(None, ["/Employees"])

    [cond] = f.must
    assert cond.key == "allowed_groups"
    assert cond.match == models.MatchAny(any=["/Employees"])


def test_filter_combines_type_and_groups():
    f = _retriever()._filter("excel_summary", ["/HR"])

    assert [c.key for c in f.must] == ["type", "allowed_groups"]


def test_no_groups_means_no_filter_but_empty_groups_match_nothing():
    retriever = _retriever()

    assert retriever._filter(None, None) is None
    assert retriever._filter(None, []).must[0].match == models.MatchAny(any=[])


def test_groups_of_reads_the_access_context_and_defaults_to_no_filter():
    from ai_learning_project.tools.schemas import Access, groups_of

    assert groups_of(SimpleNamespace(context=Access(["/HR"]))) == ["/HR"]
    assert groups_of(SimpleNamespace(context=None)) is None
    assert groups_of(None) is None
