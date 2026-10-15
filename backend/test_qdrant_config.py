from app.infrastructure.qdrant import get_qdrant_client

from app.knowledge.vector_store import (
    COLLECTION_NAME,
)


client = get_qdrant_client()

collection = client.get_collection(
    COLLECTION_NAME
)

print("Collection:", COLLECTION_NAME)

print("\nHNSW configuration:")
print(collection.config.hnsw_config)

print("\nVector configuration:")
print(collection.config.params)

client.close()