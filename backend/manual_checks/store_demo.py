import os
from qdrant_client import models
from app.config.application import APPLICATION_CONFIG
from app.knowledge.loader import load_knowledge_sources
from app.knowledge.chunker import chunk_text
from app.knowledge.embedder import create_embeddings

from app.infrastructure.qdrant import get_qdrant_client

from app.knowledge.vector_store import (
    create_knowledge_collection,
    store_chunks,
    COLLECTION_NAME,
)


documents = load_knowledge_sources(
    APPLICATION_CONFIG["knowledge"]
)

product_guide = next(
    document
    for document in documents
    if document["id"] == "product-guide"
)

chunks = chunk_text(
    product_guide["content"]
)

embeddings = create_embeddings(
    chunks
)

client = get_qdrant_client()

if os.environ.get("ALLOW_DESTRUCTIVE_QDRANT_RESET") != "YES":
    client.close()
    raise SystemExit(
        "Safety stop: this legacy demo deletes every point in the "
        "application_knowledge collection. Only use it against a disposable "
        "local Qdrant database."
    )

client.delete(
    collection_name=COLLECTION_NAME,
    points_selector=models.FilterSelector(
        filter=models.Filter()
    ),
    wait=True,
)

create_knowledge_collection(client)

store_chunks(
    client=client,
    chunks=chunks,
    embeddings=embeddings,
    source_id="product-guide",
    document_id="product-guide",
)

collection_info = client.get_collection(
    COLLECTION_NAME
)

print("Chunks:", len(chunks))
print("Embeddings:", len(embeddings))
print(
    "Qdrant vectors:",
    collection_info.points_count,
)

client.close()
