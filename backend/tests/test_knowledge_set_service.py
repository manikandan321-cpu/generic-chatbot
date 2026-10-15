import pytest

from app.knowledge import knowledge_set_service as service


class FakeClient:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def make_document(document_id):
    return {
        "id": document_id,
        "content": f"Content for {document_id}",
        "source_type": "file",
        "capabilities": ["application_information"],
    }


def make_source(source_id):
    return {
        "id": source_id,
        "type": "file",
        "location": f"knowledge/{source_id}.md",
        "capabilities": ["application_information"],
    }


def test_empty_knowledge_is_a_valid_no_op(monkeypatch):
    def unexpected_call():
        raise AssertionError("Qdrant must not open for empty knowledge.")

    monkeypatch.setattr(service, "get_qdrant_client", unexpected_call)

    result = service.stage_knowledge_set({"sources": []})

    assert result["status"] == "staged"
    assert result["empty"] is True
    assert result["source_count"] == 0
    assert result["document_count"] == 0
    assert result["chunk_count"] == 0


def test_source_failure_prevents_any_qdrant_write(monkeypatch):
    def unexpected_call():
        raise AssertionError("Qdrant must not open after a load failure.")

    monkeypatch.setattr(
        service,
        "load_knowledge_sources_with_errors",
        lambda config: (
            [make_document("manual")],
            [
                {
                    "source_id": "website",
                    "status": "failed",
                    "error": "Source unavailable",
                }
            ],
        ),
    )
    monkeypatch.setattr(service, "get_qdrant_client", unexpected_call)

    with pytest.raises(service.KnowledgeSetIngestionError) as error:
        service.stage_knowledge_set(
            {"sources": [make_source("manual"), make_source("website")]}
        )

    assert len(error.value.source_failures) == 1


def test_successful_staging_uses_one_set_id_for_all_documents(monkeypatch):
    client = FakeClient()
    written_sets = []

    documents = [
        make_document("manual"),
        make_document("policy"),
    ]

    monkeypatch.setattr(
        service,
        "load_knowledge_sources_with_errors",
        lambda config: (documents, []),
    )
    monkeypatch.setattr(service, "get_qdrant_client", lambda: client)
    monkeypatch.setattr(service, "create_knowledge_collection", lambda c: None)
    monkeypatch.setattr(service, "chunk_text", lambda content: ["chunk"])
    monkeypatch.setattr(
        service,
        "create_embeddings",
        lambda chunks: [[0.1]],
    )

    monkeypatch.setattr(
        service,
        "store_chunks",
        lambda **kwargs: written_sets.append(
            kwargs["knowledge_set_id"]
        ),
    )

    result = service.stage_knowledge_set(
        {"sources": [make_source("manual"), make_source("policy")]}
    )

    assert result["status"] == "staged"
    assert result["empty"] is False
    assert result["document_count"] == 2
    assert result["chunk_count"] == 2
    assert len(written_sets) == 2
    assert set(written_sets) == {result["knowledge_set_id"]}
    assert client.closed is True


def test_index_failure_cleans_only_the_staged_set(monkeypatch):
    client = FakeClient()
    cleanup_ids = []
    store_calls = 0

    def fake_store(**kwargs):
        nonlocal store_calls
        store_calls += 1

        if store_calls == 2:
            raise RuntimeError("Simulated indexing failure")

    monkeypatch.setattr(
        service,
        "load_knowledge_sources_with_errors",
        lambda config: (
            [make_document("first"), make_document("second")],
            [],
        ),
    )
    monkeypatch.setattr(service, "get_qdrant_client", lambda: client)
    monkeypatch.setattr(service, "create_knowledge_collection", lambda c: None)
    monkeypatch.setattr(service, "chunk_text", lambda content: ["chunk"])
    monkeypatch.setattr(
        service,
        "create_embeddings",
        lambda chunks: [[0.1]],
    )
    monkeypatch.setattr(service, "store_chunks", fake_store)
    monkeypatch.setattr(
        service,
        "delete_knowledge_set",
        lambda **kwargs: cleanup_ids.append(kwargs["knowledge_set_id"]),
    )

    with pytest.raises(service.KnowledgeSetIngestionError) as error:
        service.stage_knowledge_set(
            {"sources": [make_source("first"), make_source("second")]}
        )

    assert cleanup_ids == [error.value.knowledge_set_id]
    assert error.value.cleanup_warning is False
    assert client.closed is True


def test_staging_failure_reports_cleanup_warning(monkeypatch):
    client = FakeClient()

    monkeypatch.setattr(
        service,
        "load_knowledge_sources_with_errors",
        lambda config: ([make_document("manual")], []),
    )
    monkeypatch.setattr(service, "get_qdrant_client", lambda: client)
    monkeypatch.setattr(service, "create_knowledge_collection", lambda c: None)
    monkeypatch.setattr(service, "chunk_text", lambda content: ["chunk"])
    monkeypatch.setattr(
        service,
        "create_embeddings",
        lambda chunks: [[0.1]],
    )
    monkeypatch.setattr(
        service,
        "store_chunks",
        lambda **kwargs: (_ for _ in ()).throw(
            RuntimeError("Simulated write failure")
        ),
    )
    monkeypatch.setattr(
        service,
        "delete_knowledge_set",
        lambda **kwargs: (_ for _ in ()).throw(
            RuntimeError("Simulated cleanup failure")
        ),
    )

    with pytest.raises(service.KnowledgeSetIngestionError) as error:
        service.stage_knowledge_set(
            {"sources": [make_source("manual")]}
        )

    assert error.value.cleanup_warning is True
    assert client.closed is True


def test_duplicate_source_ids_are_rejected_before_loading(monkeypatch):
    def unexpected_load(config):
        raise AssertionError("Invalid source IDs must be rejected first.")

    monkeypatch.setattr(
        service,
        "load_knowledge_sources_with_errors",
        unexpected_load,
    )

    with pytest.raises(ValueError, match="must be unique"):
        service.stage_knowledge_set(
            {"sources": [make_source("manual"), make_source("manual")]}
        )