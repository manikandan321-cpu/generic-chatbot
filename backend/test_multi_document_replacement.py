from qdrant_client import models

from app.infrastructure.qdrant import get_qdrant_client

from app.knowledge.vector_store import (
    COLLECTION_NAME,
    create_knowledge_collection,
    delete_document_chunks,
    store_chunks,
)


def count_document_chunks(
    client,
    document_id: str,
) -> int:
    """
    Count how many Qdrant points belong to one document.
    """

    result = client.count(
        collection_name=COLLECTION_NAME,
        count_filter=models.Filter(
            must=[
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchValue(
                        value=document_id,
                    ),
                )
            ]
        ),
        exact=True,
    )

    return result.count


# --------------------------------------------------
# Connect to this deployment's Qdrant
# --------------------------------------------------

client = get_qdrant_client()

create_knowledge_collection(client)


# --------------------------------------------------
# Start clean for this DEVELOPMENT test only
# --------------------------------------------------

client.delete(
    collection_name=COLLECTION_NAME,
    points_selector=models.FilterSelector(
        filter=models.Filter()
    ),
    wait=True,
)


# --------------------------------------------------
# DOCUMENT A
# --------------------------------------------------

document_a_chunks = [
    "Tomatoes are available as a fresh vegetable.",
    "Onions are available as a fresh vegetable.",
    "Apples are available as a fresh fruit.",
]

document_a_embeddings = [
    [0.1] * 384,
    [0.2] * 384,
    [0.3] * 384,
]


# --------------------------------------------------
# DOCUMENT B
# --------------------------------------------------

document_b_chunks = [
    "Orders are delivered from 8 AM to 8 PM.",
    "Customers can track their delivery from the application.",
]

document_b_embeddings = [
    [0.4] * 384,
    [0.5] * 384,
]


# --------------------------------------------------
# INSERT DOCUMENT A
# --------------------------------------------------

store_chunks(
    client=client,
    chunks=document_a_chunks,
    embeddings=document_a_embeddings,
    source_id="product-guide",
    document_id="product-guide",
)


# --------------------------------------------------
# INSERT DOCUMENT B
# --------------------------------------------------

store_chunks(
    client=client,
    chunks=document_b_chunks,
    embeddings=document_b_embeddings,
    source_id="delivery-policy",
    document_id="delivery-policy",
)


# --------------------------------------------------
# CHECK BEFORE REPLACEMENT
# --------------------------------------------------

total_before = client.get_collection(
    COLLECTION_NAME
).points_count

a_before = count_document_chunks(
    client,
    "product-guide",
)

b_before = count_document_chunks(
    client,
    "delivery-policy",
)

print("\nBEFORE REPLACEMENT")
print("------------------")
print("Product guide:", a_before)
print("Delivery policy:", b_before)
print("Total vectors:", total_before)


# --------------------------------------------------
# REPLACE DOCUMENT A
#
# New version has ONLY 1 chunk.
# --------------------------------------------------

new_document_a_chunks = [
    "Tomatoes, onions, and apples are available.",
]

new_document_a_embeddings = [
    [0.6] * 384,
]


delete_document_chunks(
    client=client,
    document_id="product-guide",
)

store_chunks(
    client=client,
    chunks=new_document_a_chunks,
    embeddings=new_document_a_embeddings,
    source_id="product-guide",
    document_id="product-guide",
)


# --------------------------------------------------
# CHECK AFTER REPLACEMENT
# --------------------------------------------------

total_after = client.get_collection(
    COLLECTION_NAME
).points_count

a_after = count_document_chunks(
    client,
    "product-guide",
)

b_after = count_document_chunks(
    client,
    "delivery-policy",
)

print("\nAFTER REPLACEMENT")
print("-----------------")
print("Product guide:", a_after)
print("Delivery policy:", b_after)
print("Total vectors:", total_after)


client.close()