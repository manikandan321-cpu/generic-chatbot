from app.knowledge.embedder import create_embeddings

from app.knowledge.vector_store import (
    get_qdrant_client,
    COLLECTION_NAME,
)


# The user's question.
query = "Which fresh vegetables are available?"


# Convert the question into a vector.
query_vector = create_embeddings(
    [query]
)[0]


# Connect to our persistent Qdrant database.
client = get_qdrant_client()


# Search Qdrant for the most similar stored vectors.
results = client.query_points(
    collection_name=COLLECTION_NAME,
    query=query_vector,
    limit=3,
    with_payload=True,
).points


print("Query:")
print(query)

print("\nQdrant search results:")

for rank, result in enumerate(
    results,
    start=1,
):
    print(
        f"\nRank {rank}"
    )

    print(
        f"Score: {result.score:.4f}"
    )

    print(
        f"Application: "
        f"{result.payload['application_id']}"
    )

    print(
        f"Source: "
        f"{result.payload['source_id']}"
    )

    print(
        f"Chunk index: "
        f"{result.payload['chunk_index']}"
    )

    print(
        f"Text:\n"
        f"{result.payload['text']}"
    )


client.close()