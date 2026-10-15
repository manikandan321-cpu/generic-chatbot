from app.infrastructure.qdrant import get_qdrant_client

from app.knowledge.vector_store import (
    COLLECTION_NAME,
    create_knowledge_collection,
)


client = get_qdrant_client()

create_knowledge_collection(client)

collection = client.get_collection(
    COLLECTION_NAME
)

print("Collection:", COLLECTION_NAME)

print("\nPayload indexes:")

print(
    collection.payload_schema
)

client.close()