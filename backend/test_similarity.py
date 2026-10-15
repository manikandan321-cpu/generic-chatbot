from app.config.application import APPLICATION_CONFIG
from app.knowledge.loader import load_knowledge_sources
from app.knowledge.chunker import chunk_text
from app.knowledge.embedder import create_embeddings
from app.knowledge.similarity import search_similar


# Load the knowledge sources configured
# for the current application.
documents = load_knowledge_sources(
    APPLICATION_CONFIG["knowledge"]
)


# Find our product guide document.
product_guide = next(
    document
    for document in documents
    if document["id"] == "product-guide"
)


# Split the document into chunks.
chunks = chunk_text(
    product_guide["content"]
)


# Create an embedding for every chunk.
chunk_vectors = create_embeddings(
    chunks
)


# This is the user's question.
query = "Which fresh vegetables are available?"


# Create an embedding for the user's question.
query_vector = create_embeddings(
    [query]
)[0]


# Find the most similar chunks.
results = search_similar(
    query_vector,
    chunk_vectors,
    top_k=3,
)


print("Query:")
print(query)

print("\nSimilarity results:")

for rank, result in enumerate(
    results,
    start=1,
):
    chunk_index = result["index"]
    score = result["score"]

    print(
        f"Rank {rank}: "
        f"Chunk {chunk_index + 1} "
        f"| Similarity: {score:.4f}"
    )


print("\nRetrieved chunks:")

for result in results:
    chunk_index = result["index"]

    print(
        f"\n--- Chunk {chunk_index + 1} ---"
    )

    print(
        chunks[chunk_index]
    )