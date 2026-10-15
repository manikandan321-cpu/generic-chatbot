
from uuid import UUID, uuid5

from qdrant_client import QdrantClient, models

from app.infrastructure.qdrant import (
    QDRANT_MODE,
    get_qdrant_client,
)


# ============================================================
# Knowledge vector store configuration
# ============================================================

COLLECTION_NAME = "application_knowledge"
VECTOR_SIZE = 384

POINT_ID_NAMESPACE = UUID(
    "6ba7b810-9dad-11d1-80b4-00c04fd430c8"
)

SCROLL_PAGE_SIZE = 256
DELETE_BATCH_SIZE = 256


def build_point_id(
    document_id: str,
    chunk_index: int,
    version_id: str | None = None,
    knowledge_set_id: str | None = None,
) -> str:
    """
    Build a deterministic UUID for one knowledge chunk.

    Legacy document ingestion retains its existing ID behavior.
    Whole knowledge-set ingestion includes the knowledge-set ID,
    allowing new and active sets to coexist in Qdrant.
    """
    if knowledge_set_id is not None:
        if (
            not isinstance(knowledge_set_id, str)
            or not knowledge_set_id.strip()
        ):
            raise ValueError("Knowledge-set ID must not be empty.")

        key = (
            f"{document_id}:"
            f"{knowledge_set_id}:"
            f"{version_id or 'unversioned'}:"
            f"{chunk_index}"
        )
    elif version_id is None:
        key = f"{document_id}:{chunk_index}"
    else:
        key = f"{document_id}:{version_id}:{chunk_index}"

    return str(uuid5(POINT_ID_NAMESPACE, key))


def create_knowledge_collection(
    client: QdrantClient,
) -> None:
    """Create the collection and required server-side payload indexes."""
    if not client.collection_exists(COLLECTION_NAME):
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=models.VectorParams(
                size=VECTOR_SIZE,
                distance=models.Distance.COSINE,
            ),
            hnsw_config=models.HnswConfigDiff(
                m=16,
                ef_construct=100,
            ),
        )

    if QDRANT_MODE != "server":
        return

    for field_name in (
        "document_id",
        "source_id",
        "ingestion_version",
        "knowledge_set_id",
    ):
        client.create_payload_index(
            collection_name=COLLECTION_NAME,
            field_name=field_name,
            field_schema=models.PayloadSchemaType.KEYWORD,
            wait=True,
        )


def store_chunks(
    client: QdrantClient,
    chunks: list[str],
    embeddings: list[list[float]],
    source_id: str,
    document_id: str,
    version_id: str | None = None,
    knowledge_set_id: str | None = None,
) -> None:
    """
    Store knowledge chunks.

    Supplying knowledge_set_id tags each point with its complete
    knowledge-set version. Existing callers can omit it to retain
    the previous document-ingestion behavior.
    """
    if len(chunks) != len(embeddings):
        raise ValueError(
            "Number of chunks must match number of embeddings."
        )

    if knowledge_set_id is not None and (
        not isinstance(knowledge_set_id, str)
        or not knowledge_set_id.strip()
    ):
        raise ValueError("Knowledge-set ID must not be empty.")

    points: list[models.PointStruct] = []

    for index, (chunk, embedding) in enumerate(
        zip(chunks, embeddings)
    ):
        payload = {
            "source_id": source_id,
            "document_id": document_id,
            "chunk_index": index,
            "text": chunk,
        }

        if version_id is not None:
            payload["ingestion_version"] = version_id

        if knowledge_set_id is not None:
            payload["knowledge_set_id"] = knowledge_set_id

        points.append(
            models.PointStruct(
                id=build_point_id(
                    document_id=document_id,
                    chunk_index=index,
                    version_id=version_id,
                    knowledge_set_id=knowledge_set_id,
                ),
                vector=embedding,
                payload=payload,
            )
        )

    client.upsert(
        collection_name=COLLECTION_NAME,
        points=points,
        wait=True,
    )


def _scroll_document_points(client, document_id: str):
    """Yield all points belonging to one logical document."""
    offset = None

    while True:
        points, next_offset = client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(value=document_id),
                    )
                ]
            ),
            limit=SCROLL_PAGE_SIZE,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )

        for point in points:
            yield point

        if next_offset is None:
            break

        offset = next_offset


def _delete_point_ids(client, point_ids: list) -> None:
    """Delete point IDs in bounded batches."""
    for start in range(0, len(point_ids), DELETE_BATCH_SIZE):
        batch = point_ids[start:start + DELETE_BATCH_SIZE]

        if not batch:
            continue

        client.delete(
            collection_name=COLLECTION_NAME,
            points_selector=models.PointIdsList(points=batch),
            wait=True,
        )


def delete_document_chunks(
    client: QdrantClient,
    document_id: str,
) -> None:
    """Delete every chunk belonging to one document."""
    client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(value=document_id),
                    )
                ]
            )
        ),
        wait=True,
    )


def delete_document_version(
    client: QdrantClient,
    document_id: str,
    version_id: str,
) -> None:
    """Remove a failed document version without deleting other versions."""
    client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(value=document_id),
                    ),
                    models.FieldCondition(
                        key="ingestion_version",
                        match=models.MatchValue(value=version_id),
                    ),
                ]
            )
        ),
        wait=True,
    )


def delete_document_chunks_except_version(
    client: QdrantClient,
    document_id: str,
    version_id: str,
) -> None:
    """Remove older versions of one document after replacement succeeds."""
    old_point_ids = []

    for point in _scroll_document_points(client, document_id):
        payload = point.payload or {}

        if payload.get("ingestion_version") != version_id:
            old_point_ids.append(point.id)

    _delete_point_ids(client, old_point_ids)


def delete_knowledge_set(
    client: QdrantClient,
    knowledge_set_id: str,
) -> None:
    """
    Delete one knowledge set.

    This is intended for cleaning up a failed or abandoned staging set.
    Do not call it for the currently active set.
    """
    if not isinstance(knowledge_set_id, str) or not knowledge_set_id.strip():
        raise ValueError("Knowledge-set ID must not be empty.")

    client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="knowledge_set_id",
                        match=models.MatchValue(
                            value=knowledge_set_id
                        ),
                    )
                ]
            )
        ),
        wait=True,
    )


def delete_knowledge_except_set(
    client: QdrantClient,
    active_knowledge_set_id: str,
) -> None:
    """
    Delete points not belonging to the specified active knowledge set.

    Call only AFTER the new set has been activated successfully.
    This also selects legacy points without knowledge_set_id metadata.
    """
    if (
        not isinstance(active_knowledge_set_id, str)
        or not active_knowledge_set_id.strip()
    ):
        raise ValueError("Active knowledge-set ID must not be empty.")

    client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must_not=[
                    models.FieldCondition(
                        key="knowledge_set_id",
                        match=models.MatchValue(
                            value=active_knowledge_set_id
                        ),
                    )
                ]
            )
        ),
        wait=True,
    )


def search_chunks(
    client: QdrantClient,
    query_vector: list[float],
    top_k: int = 5,
    score_threshold: float | None = None,
    knowledge_set_id: str | None = None,
):
    """
    Search only within the specified knowledge set.

    Fail closed when no version is provided. Never fall back to
    searching every vector in the collection.
    """
    if (
        not isinstance(knowledge_set_id, str)
        or not knowledge_set_id.strip()
    ):
        return []

    return client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        query_filter=models.Filter(
            must=[
                models.FieldCondition(
                    key="knowledge_set_id",
                    match=models.MatchValue(
                        value=knowledge_set_id
                    ),
                )
            ]
        ),
        limit=top_k,
        score_threshold=score_threshold,
        with_payload=True,
    ).points


def get_vector_store_client() -> QdrantClient:
    """Get the client for this chatbot deployment's Qdrant instance."""
    return get_qdrant_client()