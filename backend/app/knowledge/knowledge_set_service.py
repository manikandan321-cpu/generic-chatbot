import logging
from typing import Any
from uuid import uuid4

from app.infrastructure.qdrant import get_qdrant_client

from app.knowledge.chunker import chunk_text
from app.knowledge.embedder import create_embeddings
from app.knowledge.loader import load_knowledge_sources_with_errors
from app.knowledge.vector_store import (
    create_knowledge_collection,
    delete_knowledge_set,
    store_chunks,
)


logger = logging.getLogger(__name__)


class KnowledgeSetIngestionError(RuntimeError):
    """Raised when a complete knowledge set cannot be prepared."""

    def __init__(
        self,
        message: str,
        *,
        knowledge_set_id: str,
        source_failures: list[dict[str, Any]] | None = None,
        cleanup_warning: bool = False,
    ):
        super().__init__(message)
        self.knowledge_set_id = knowledge_set_id
        self.source_failures = source_failures or []
        self.cleanup_warning = cleanup_warning


def stage_knowledge_set(
    knowledge_config: dict[str, Any],
) -> dict[str, Any]:
    """
    Prepare a complete knowledge set without activating it.

    All configured sources must load successfully. Every document is
    indexed under the same knowledge-set ID, while its document chunks
    retain their own ingestion version.

    The previously active knowledge set is never deleted here.
    Activation and old-set cleanup belong to a later publishing step.
    """
    if not isinstance(knowledge_config, dict):
        raise ValueError("Knowledge configuration must be an object.")

    sources = knowledge_config.get("sources", [])

    if not isinstance(sources, list):
        raise ValueError("Knowledge sources must be a list.")

    knowledge_set_id = uuid4().hex

    # An intentionally empty knowledge configuration is valid.
    # It creates no Qdrant data and does not remove the active set.
    if not sources:
        return {
            "knowledge_set_id": knowledge_set_id,
            "status": "staged",
            "empty": True,
            "source_count": 0,
            "document_count": 0,
            "chunk_count": 0,
        }

    source_ids = []

    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("A configured knowledge source is invalid.")

        source_id = source.get("id")

        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("A knowledge source ID is invalid.")

        source_ids.append(source_id.strip())

    if len(source_ids) != len(set(source_ids)):
        raise ValueError("Knowledge source IDs must be unique.")

    # Load every source before writing anything to Qdrant.
    documents, source_failures = load_knowledge_sources_with_errors(
        knowledge_config
    )

    if source_failures:
        raise KnowledgeSetIngestionError(
            "The knowledge set could not be prepared because one or more "
            "sources failed to load.",
            knowledge_set_id=knowledge_set_id,
            source_failures=source_failures,
        )

    if len(documents) != len(sources):
        raise KnowledgeSetIngestionError(
            "The number of loaded documents does not match the configured "
            "knowledge sources.",
            knowledge_set_id=knowledge_set_id,
        )

    document_ids = [
        document.get("id")
        for document in documents
        if isinstance(document, dict)
    ]

    if (
        len(document_ids) != len(documents)
        or any(
            not isinstance(document_id, str) or not document_id.strip()
            for document_id in document_ids
        )
        or len(document_ids) != len(set(document_ids))
    ):
        raise KnowledgeSetIngestionError(
            "Loaded knowledge documents have invalid or duplicate IDs.",
            knowledge_set_id=knowledge_set_id,
        )

    client = get_qdrant_client()
    collection_ready = False

    total_chunks = 0

    try:
        create_knowledge_collection(client)
        collection_ready = True

        for document in documents:
            document_id = document["id"].strip()
            content = document.get("content")

            if not isinstance(content, str) or not content.strip():
                raise ValueError(
                    f"Document '{document_id}' has no usable text content."
                )

            chunks = chunk_text(content.strip())

            if not chunks:
                raise ValueError(
                    f"Document '{document_id}' produced no chunks."
                )

            embeddings = create_embeddings(chunks)

            if len(chunks) != len(embeddings):
                raise ValueError(
                    f"Document '{document_id}' produced a different "
                    "number of chunks and embeddings."
                )

            store_chunks(
                client=client,
                chunks=chunks,
                embeddings=embeddings,
                source_id=document_id,
                document_id=document_id,
                version_id=uuid4().hex,
                knowledge_set_id=knowledge_set_id,
            )

            total_chunks += len(chunks)

        return {
            "knowledge_set_id": knowledge_set_id,
            "status": "staged",
            "empty": False,
            "source_count": len(sources),
            "document_count": len(documents),
            "chunk_count": total_chunks,
        }

    except Exception as exc:
        logger.exception(
            "Could not stage knowledge set '%s'.",
            knowledge_set_id,
        )

        cleanup_warning = False

        # Remove only this unactivated staging set. Never remove the
        # previously active knowledge set from this function.
        if collection_ready:
            try:
                delete_knowledge_set(
                    client=client,
                    knowledge_set_id=knowledge_set_id,
                )
            except Exception:
                cleanup_warning = True
                logger.exception(
                    "Cleanup failed for staging set '%s'.",
                    knowledge_set_id,
                )

        raise KnowledgeSetIngestionError(
            "Knowledge-set staging failed. The previous active set "
            "has not been replaced.",
            knowledge_set_id=knowledge_set_id,
            cleanup_warning=cleanup_warning,
        ) from exc

    finally:
        client.close()