from app.config.application import APPLICATION_CONFIG
from app.knowledge.loader import load_knowledge_sources
from app.knowledge.chunker import chunk_text
from app.knowledge.embedder import create_embeddings

from app.infrastructure.qdrant import get_qdrant_client

from app.knowledge.vector_store import (
    COLLECTION_NAME,
    create_knowledge_collection,
    delete_document_chunks,
    store_chunks,
)


documents = load_knowledge_sources(
    APPLICATION_CONFIG["knowledge"]
)

product_guide = next(
    document
    for document in documents
    if document["id"] == "product-guide"
)

client = get_qdrant_client()

create_knowledge_collection(client)


# --------------------------------------------------
# FIRST INGESTION
# --------------------------------------------------

chunks = chunk_text(
    product_guide["content"]
)

embeddings = create_embeddings(
    chunks
)

delete_document_chunks(
    client=client,
    document_id="product-guide",
)

store_chunks(
    client=client,
    chunks=chunks,
    embeddings=embeddings,
    source_id="product-guide",
    document_id="product-guide",
)


first_count = client.get_collection(
    COLLECTION_NAME
).points_count

print("After first ingestion:", first_count)


# --------------------------------------------------
# SECOND INGESTION
# Same document is processed again.
# --------------------------------------------------

chunks = chunk_text(
    product_guide["content"]
)

embeddings = create_embeddings(
    chunks
)

delete_document_chunks(
    client=client,
    document_id="product-guide",
)

store_chunks(
    client=client,
    chunks=chunks,
    embeddings=embeddings,
    source_id="product-guide",
    document_id="product-guide",
)


second_count = client.get_collection(
    COLLECTION_NAME
).points_count

print("After second ingestion:", second_count)


client.close()