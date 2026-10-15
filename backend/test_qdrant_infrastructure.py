from app.infrastructure.qdrant import get_qdrant_client


client = get_qdrant_client()

print("Qdrant infrastructure connection: OK")

print(
    "Collections:",
    client.get_collections(),
)

client.close()