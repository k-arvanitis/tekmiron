from types import SimpleNamespace
from unittest.mock import Mock, patch

from tekmiron.retrieval import vector_store


def _client(existing):
    client = Mock()
    client.get_collections.return_value.collections = [SimpleNamespace(name=n) for n in existing]
    return client


def test_creates_missing_collections_on_empty_qdrant():
    client = _client([])
    with patch.object(vector_store, "create_collection") as create:
        vector_store.ensure_collections(client)
    assert {call.args[1] for call in create.call_args_list} == {"rag-chunks", "rag-summaries"}


def test_survives_another_process_creating_it_first():
    client = _client([])
    client.collection_exists.return_value = True  # api created it between our list and create
    with patch.object(vector_store, "create_collection", side_effect=RuntimeError("409")):
        vector_store.ensure_collections(client)


def test_still_raises_when_create_fails_for_another_reason():
    client = _client([])
    client.collection_exists.return_value = False
    with patch.object(vector_store, "create_collection", side_effect=RuntimeError("boom")):
        try:
            vector_store.ensure_collections(client)
        except RuntimeError:
            return
    raise AssertionError("should have raised")


def test_leaves_existing_collections_alone():
    client = _client(["rag-chunks", "rag-summaries"])
    with patch.object(vector_store, "create_collection") as create:
        vector_store.ensure_collections(client)
    create.assert_not_called()
