import logging
from typing import Any
from uuid import uuid4

from app.infrastructure.qdrant import get_qdrant_client

from app.knowledge.chunker import chunk_text
from app.knowledge.embedder import create_embeddings
from app.knowledge.loader import load_knowledge_sources_with_errors
from app.knowledge.vector_store import (
    create_knowledge_collection,
    delete_document_chunks_except_version,
    delete_document_version,
    store_chunks,
)


logger = logging.getLogger(__name__)


def ingest_document(
    client,
    document: dict[str, Any],
) -> dict[str, Any]:
    """Ingest one document while preserving the prior indexed version.

    New chunks are written under a unique ingestion version first. Only after
    the complete upsert succeeds are older chunks deleted. If the new write
    fails, a best-effort cleanup removes staged points and leaves the old
    version intact.
    """
    if not isinstance(document, dict):
        raise ValueError("The knowledge document is invalid.")

    raw_document_id = document.get("id")
    if not isinstance(raw_document_id, str) or not raw_document_id.strip():
        raise ValueError("The knowledge document ID is invalid.")
    document_id = raw_document_id.strip()

    content = document.get("content")
    if not isinstance(content, str):
        raise ValueError(
            f"Document '{document_id}' does not contain text content."
        )

    content = content.strip()
    if not content:
        raise ValueError(f"Document '{document_id}' is empty.")

    chunks = chunk_text(content)
    if not chunks:
        raise ValueError(
            f"Document '{document_id}' produced no chunks."
        )

    embeddings = create_embeddings(chunks)
    if len(chunks) != len(embeddings):
        raise ValueError(
            f"Document '{document_id}' produced {len(chunks)} chunks but "
            f"{len(embeddings)} embeddings."
        )

    version_id = uuid4().hex

    try:
        store_chunks(
            client=client,
            chunks=chunks,
            embeddings=embeddings,
            source_id=document_id,
            document_id=document_id,
            version_id=version_id,
        )
    except Exception:
        # Qdrant may have accepted part of a failed batch. Remove only this
        # staged version; never delete the previously indexed document here.
        try:
            delete_document_version(
                client=client,
                document_id=document_id,
                version_id=version_id,
            )
        except Exception:
            logger.exception(
                "Could not clean staged chunks for document '%s'.",
                document_id,
            )
        raise

    try:
        delete_document_chunks_except_version(
            client=client,
            document_id=document_id,
            version_id=version_id,
        )
    except Exception:
        # The new full version is already stored. Retain it and report that
        # old-version cleanup needs attention rather than reporting data loss.
        logger.exception(
            "New version of document '%s' was stored, but older chunks "
            "could not be fully cleaned up.",
            document_id,
        )
        return {
            "document_id": document_id,
            "chunks": len(chunks),
            "embeddings": len(embeddings),
            "status": "ingested_with_cleanup_warning",
            "warning": (
                "The new version was stored, but older chunks could not "
                "be fully cleaned up."
            ),
        }

    return {
        "document_id": document_id,
        "chunks": len(chunks),
        "embeddings": len(embeddings),
        "status": "ingested",
    }


def ingest_configured_knowledge(
    knowledge_config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Load and ingest whichever knowledge-source types were configured.

    Document-only, URL-only, both, and no-source configurations are accepted.
    Individual source load/ingestion failures are reported in the results and
    do not stop other usable documents from being processed.
    """
    documents, source_failures = load_knowledge_sources_with_errors(
        knowledge_config
    )
    results = list(source_failures)

    # No knowledge configured is a valid no-op; a host app may rely entirely
    # on APIs and therefore does not need a Qdrant ingestion run.
    if not documents:
        return results

    client = get_qdrant_client()

    try:
        create_knowledge_collection(client)

        for document in documents:
            try:
                result = ingest_document(
                    client=client,
                    document=document,
                )
                results.append(result)
            except Exception:
                document_id = document.get("id", "unknown")
                logger.exception(
                    "Could not ingest knowledge document '%s'.",
                    document_id,
                )
                results.append(
                    {
                        "document_id": str(document_id),
                        "status": "failed",
                        "error": "The knowledge document could not be indexed.",
                    }
                )

        return results

    finally:
        client.close()
