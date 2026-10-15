
from types import SimpleNamespace

from app.knowledge.vector_store import (
    build_point_id,
    delete_knowledge_except_set,
    delete_knowledge_set,
    search_chunks,
    store_chunks,
)


class FakeQdrantClient:
    def __init__(self):
        self.query_arguments = None
        self.delete_arguments = None
        self.upsert_arguments = None

    def query_points(self, **kwargs):
        self.query_arguments = kwargs
        return SimpleNamespace(points=[])

    def delete(self, **kwargs):
        self.delete_arguments = kwargs

    def upsert(self, **kwargs):
        self.upsert_arguments = kwargs


def test_point_ids_are_separate_between_knowledge_sets():
    old_id = build_point_id(
        document_id="guide",
        chunk_index=0,
        version_id="doc-v1",
        knowledge_set_id="set-v1",
    )
    new_id = build_point_id(
        document_id="guide",
        chunk_index=0,
        version_id="doc-v2",
        knowledge_set_id="set-v2",
    )

    assert old_id != new_id


def test_store_chunks_records_knowledge_set_id():
    client = FakeQdrantClient()

    store_chunks(
        client=client,
        chunks=["A sample knowledge chunk."],
        embeddings=[[0.1, 0.2]],
        source_id="guide",
        document_id="guide",
        version_id="doc-v2",
        knowledge_set_id="set-v2",
    )

    point = client.upsert_arguments["points"][0]

    assert point.payload["knowledge_set_id"] == "set-v2"
    assert point.payload["ingestion_version"] == "doc-v2"


def test_search_filters_to_requested_knowledge_set():
    client = FakeQdrantClient()

    result = search_chunks(
        client=client,
        query_vector=[0.1, 0.2],
        knowledge_set_id="set-v2",
    )

    assert result == []
    assert client.query_arguments is not None

    query_filter = client.query_arguments["query_filter"]

    assert len(query_filter.must) == 1
    assert query_filter.must[0].key == "knowledge_set_id"
    assert query_filter.must[0].match.value == "set-v2"


def test_search_without_version_does_not_query_qdrant():
    client = FakeQdrantClient()

    result = search_chunks(
        client=client,
        query_vector=[0.1, 0.2],
    )

    assert result == []
    assert client.query_arguments is None


def test_failed_staging_set_cleanup_targets_only_that_set():
    client = FakeQdrantClient()

    delete_knowledge_set(
        client=client,
        knowledge_set_id="failed-set",
    )

    selector = client.delete_arguments["points_selector"]
    condition = selector.filter.must[0]

    assert condition.key == "knowledge_set_id"
    assert condition.match.value == "failed-set"


def test_old_set_cleanup_preserves_the_requested_active_set():
    client = FakeQdrantClient()

    delete_knowledge_except_set(
        client=client,
        active_knowledge_set_id="active-set",
    )

    selector = client.delete_arguments["points_selector"]
    condition = selector.filter.must_not[0]

    assert condition.key == "knowledge_set_id"
    assert condition.match.value == "active-set"