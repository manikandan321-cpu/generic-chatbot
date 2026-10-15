import math


def cosine_similarity(
    vector_a: list[float],
    vector_b: list[float],
) -> float:
    """
    Calculate the cosine similarity between two vectors.
    """

    if len(vector_a) != len(vector_b):
        raise ValueError(
            "Vectors must have the same dimensions."
        )

    dot_product = sum(
        a * b
        for a, b in zip(vector_a, vector_b)
    )

    magnitude_a = math.sqrt(
        sum(a * a for a in vector_a)
    )

    magnitude_b = math.sqrt(
        sum(b * b for b in vector_b)
    )

    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0

    return dot_product / (
        magnitude_a * magnitude_b
    )


def search_similar(
    query_vector: list[float],
    chunk_vectors: list[list[float]],
    top_k: int = 3,
):
    """
    Find the most similar chunks to a query vector.
    """

    results = []

    for index, chunk_vector in enumerate(
        chunk_vectors
    ):
        score = cosine_similarity(
            query_vector,
            chunk_vector,
        )

        results.append(
            {
                "index": index,
                "score": score,
            }
        )

    results.sort(
        key=lambda item: item["score"],
        reverse=True,
    )

    return results[:top_k]