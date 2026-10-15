from app.config.application import APPLICATION_CONFIG

from app.knowledge.ingestion_service import (
    ingest_configured_knowledge,
)


results = ingest_configured_knowledge(
    APPLICATION_CONFIG["knowledge"]
)


print("\nINGESTION RESULTS")
print("-----------------")

for result in results:
    print(
        f"Document: {result['document_id']}"
    )

    print(
        f"Chunks: {result['chunks']}"
    )

    print(
        f"Embeddings: {result['embeddings']}"
    )

    print(
        f"Status: {result['status']}"
    )