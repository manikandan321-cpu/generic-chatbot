
from typing import Any

from app.ai.query_understanding import understand_query
from app.config.rag import (
    RETRIEVAL_SCORE_THRESHOLD,
    RETRIEVAL_TOP_K,
)
from app.knowledge.embedder import create_embeddings
from app.knowledge.vector_store import (
    get_vector_store_client,
    search_chunks,
)


def retrieve_knowledge(
    query: str,
    top_k: int = RETRIEVAL_TOP_K,
    score_threshold: float | None = RETRIEVAL_SCORE_THRESHOLD,
    knowledge_set_id: str | None = None,
) -> list[dict[str, Any]]:
    """
    Retrieve relevant chunks exclusively from one knowledge-set version.

    No version means no retrieval. This prevents accidental searches
    across old, staged, and active knowledge.
    """
    if not isinstance(query, str):
        raise TypeError("Query must be a string.")

    query = query.strip()

    if not query:
        raise ValueError("Query cannot be empty.")

    if top_k < 1:
        raise ValueError("top_k must be at least 1.")

    if score_threshold is not None:
        if not 0 <= score_threshold <= 1:
            raise ValueError(
                "score_threshold must be between 0 and 1."
            )

    # Fail closed before embedding a query or opening Qdrant.
    if (
        not isinstance(knowledge_set_id, str)
        or not knowledge_set_id.strip()
    ):
        return []

    understood_query = understand_query(query)

    query_embedding = create_embeddings(
        [understood_query]
    )[0]

    client = get_vector_store_client()

    try:
        results = search_chunks(
            client=client,
            query_vector=query_embedding,
            top_k=top_k,
            score_threshold=score_threshold,
            knowledge_set_id=knowledge_set_id,
        )

        retrieved_chunks: list[dict[str, Any]] = []

        for result in results:
            payload = result.payload or {}

            retrieved_chunks.append(
                {
                    "score": result.score,
                    "source_id": payload.get("source_id"),
                    "document_id": payload.get("document_id"),
                    "chunk_index": payload.get("chunk_index"),
                    "text": payload.get("text"),
                    "query": understood_query,
                }
            )

        return retrieved_chunks

    finally:
        client.close()