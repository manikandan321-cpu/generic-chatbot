import pytest

from app.config.validator import validate_application_config
from app.knowledge import ingestion_service, loader


def make_source(source_id, source_type):
    location = (
        "knowledge/guide.md"
        if source_type == "file"
        else "https://shop.example.com/knowledge"
    )
    return {
        "id": source_id,
        "type": source_type,
        "location": location,
        "capabilities": ["application_information"],
    }


def make_config(sources):
    return {
        "application_name": "Test host application",
        "description": "Configuration used by knowledge-ingestion tests.",
        "domains": ["general"],
        "capabilities": {
            "application_information": {
                "sources": ["knowledge"],
            },
        },
        "knowledge": {
            "sources": sources,
        },
        "api_endpoints": {},
    }


@pytest.mark.parametrize(
    "sources",
    [
        [],
        [make_source("manual", "file")],
        [make_source("website", "url")],
        [make_source("manual", "file"), make_source("website", "url")],
    ],
    ids=["no-sources", "documents-only", "links-only", "documents-and-links"],
)
def test_config_validator_accepts_optional_knowledge_source_modes(sources):
    assert validate_application_config(make_config(sources)) == []


@pytest.mark.parametrize(
    "sources",
    [
        [],
        [make_source("manual", "file")],
        [make_source("website", "url")],
        [make_source("manual", "file"), make_source("website", "url")],
    ],
    ids=["no-sources", "documents-only", "links-only", "documents-and-links"],
)
def test_loader_handles_optional_knowledge_source_modes(monkeypatch, sources):
    def fake_load_source(source):
        return {
            "id": source["id"],
            "source_type": source["type"],
            "content": f"Content from {source['id']}",
            "capabilities": source.get("capabilities", []),
            "location": source["location"],
        }

    monkeypatch.setattr(loader, "load_source", fake_load_source)

    documents, failures = loader.load_knowledge_sources_with_errors(
        {"sources": sources}
    )

    assert len(documents) == len(sources)
    assert failures == []


def test_failed_source_does_not_block_later_sources(monkeypatch):
    file_source = make_source("manual", "file")
    url_source = make_source("website", "url")

    def fake_load_source(source):
        if source["id"] == "website":
            raise ValueError("The knowledge source request timed out.")
        return {
            "id": source["id"],
            "source_type": source["type"],
            "content": "Guide content",
            "capabilities": source["capabilities"],
            "location": source["location"],
        }

    monkeypatch.setattr(loader, "load_source", fake_load_source)

    documents, failures = loader.load_knowledge_sources_with_errors(
        {"sources": [url_source, file_source]}
    )

    assert [document["id"] for document in documents] == ["manual"]
    assert len(failures) == 1
    assert failures[0]["source_id"] == "website"
    assert failures[0]["status"] == "failed"
    assert "timed out" in failures[0]["error"]


def test_no_configured_sources_is_a_valid_no_op(monkeypatch):
    def unexpected_client_call():
        raise AssertionError("Qdrant should not be opened with no sources")

    monkeypatch.setattr(
        ingestion_service,
        "get_qdrant_client",
        unexpected_client_call,
    )

    assert ingestion_service.ingest_configured_knowledge({"sources": []}) == []
    assert ingestion_service.ingest_configured_knowledge({}) == []


class FakeClient:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def test_partial_load_failure_does_not_block_successful_document(monkeypatch):
    client = FakeClient()
    document = {
        "id": "manual",
        "content": "A valid document",
        "source_type": "file",
        "capabilities": ["application_information"],
    }
    load_failure = {
        "source_id": "website",
        "source_type": "url",
        "status": "failed",
        "error": "The knowledge source request timed out.",
    }

    monkeypatch.setattr(
        ingestion_service,
        "load_knowledge_sources_with_errors",
        lambda config: ([document], [load_failure]),
    )
    monkeypatch.setattr(ingestion_service, "get_qdrant_client", lambda: client)
    monkeypatch.setattr(
        ingestion_service,
        "create_knowledge_collection",
        lambda client: None,
    )
    monkeypatch.setattr(
        ingestion_service,
        "ingest_document",
        lambda client, document: {
            "document_id": document["id"],
            "status": "ingested",
            "chunks": 1,
            "embeddings": 1,
        },
    )

    results = ingestion_service.ingest_configured_knowledge({"sources": []})

    assert [result["status"] for result in results] == ["failed", "ingested"]
    assert results[0]["source_id"] == "website"
    assert results[1]["document_id"] == "manual"
    assert client.closed is True


def test_document_ingestion_failure_does_not_stop_other_documents(monkeypatch):
    client = FakeClient()
    documents = [
        {"id": "first", "content": "First", "source_type": "file"},
        {"id": "second", "content": "Second", "source_type": "file"},
    ]

    monkeypatch.setattr(
        ingestion_service,
        "load_knowledge_sources_with_errors",
        lambda config: (documents, []),
    )
    monkeypatch.setattr(ingestion_service, "get_qdrant_client", lambda: client)
    monkeypatch.setattr(
        ingestion_service,
        "create_knowledge_collection",
        lambda client: None,
    )

    def fake_ingest_document(client, document):
        if document["id"] == "first":
            raise RuntimeError("Simulated embedding failure")
        return {
            "document_id": document["id"],
            "status": "ingested",
            "chunks": 1,
            "embeddings": 1,
        }

    monkeypatch.setattr(
        ingestion_service,
        "ingest_document",
        fake_ingest_document,
    )

    results = ingestion_service.ingest_configured_knowledge({"sources": []})

    assert [result["status"] for result in results] == ["failed", "ingested"]
    assert results[0]["document_id"] == "first"
    assert results[1]["document_id"] == "second"
    assert client.closed is True


def test_document_replacement_stores_new_version_before_removing_old(monkeypatch):
    events = []
    monkeypatch.setattr(ingestion_service, "chunk_text", lambda content: ["chunk"])
    monkeypatch.setattr(ingestion_service, "create_embeddings", lambda chunks: [[0.1]])

    def fake_store_chunks(**kwargs):
        events.append(("store", kwargs["version_id"]))

    def fake_delete_old(**kwargs):
        events.append(("delete_old", kwargs["version_id"]))

    monkeypatch.setattr(ingestion_service, "store_chunks", fake_store_chunks)
    monkeypatch.setattr(
        ingestion_service,
        "delete_document_chunks_except_version",
        fake_delete_old,
    )
    monkeypatch.setattr(
        ingestion_service,
        "delete_document_version",
        lambda **kwargs: events.append(("cleanup_staged", kwargs["version_id"])),
    )

    result = ingestion_service.ingest_document(
        client=object(),
        document={"id": "manual", "content": "Document content"},
    )

    assert result["status"] == "ingested"
    assert events[0][0] == "store"
    assert events[1] == ("delete_old", events[0][1])


def test_failed_new_write_cleans_only_staged_version_and_keeps_old(monkeypatch):
    events = []
    monkeypatch.setattr(ingestion_service, "chunk_text", lambda content: ["chunk"])
    monkeypatch.setattr(ingestion_service, "create_embeddings", lambda chunks: [[0.1]])

    def fake_store_chunks(**kwargs):
        events.append(("store", kwargs["version_id"]))
        raise RuntimeError("Simulated store failure")

    def fake_cleanup(**kwargs):
        events.append(("cleanup_staged", kwargs["version_id"]))

    def fake_delete_old(**kwargs):
        events.append(("delete_old", kwargs["version_id"]))

    monkeypatch.setattr(ingestion_service, "store_chunks", fake_store_chunks)
    monkeypatch.setattr(ingestion_service, "delete_document_version", fake_cleanup)
    monkeypatch.setattr(
        ingestion_service,
        "delete_document_chunks_except_version",
        fake_delete_old,
    )

    with pytest.raises(RuntimeError, match="store failure"):
        ingestion_service.ingest_document(
            client=object(),
            document={"id": "manual", "content": "Document content"},
        )

    assert [event[0] for event in events] == ["store", "cleanup_staged"]
    assert events[0][1] == events[1][1]


def test_cleanup_failure_keeps_new_version_and_returns_warning(monkeypatch):
    monkeypatch.setattr(ingestion_service, "chunk_text", lambda content: ["chunk"])
    monkeypatch.setattr(ingestion_service, "create_embeddings", lambda chunks: [[0.1]])
    monkeypatch.setattr(ingestion_service, "store_chunks", lambda **kwargs: None)

    def fail_cleanup(**kwargs):
        raise RuntimeError("Simulated old-version cleanup failure")

    monkeypatch.setattr(
        ingestion_service,
        "delete_document_chunks_except_version",
        fail_cleanup,
    )
    monkeypatch.setattr(
        ingestion_service,
        "delete_document_version",
        lambda **kwargs: None,
    )

    result = ingestion_service.ingest_document(
        client=object(),
        document={"id": "manual", "content": "Document content"},
    )

    assert result["status"] == "ingested_with_cleanup_warning"
    assert "older chunks" in result["warning"]
