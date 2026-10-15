from app.knowledge.vector_store import (
    get_qdrant_client,
    create_knowledge_collection,
    COLLECTION_NAME,
)


client = get_qdrant_client()

create_knowledge_collection(client)

print("Qdrant connection: OK")

print(
    "Collection exists:",
    client.collection_exists(COLLECTION_NAME),
)

print(
    "Collections:",
    client.get_collections(),
)
client.close()