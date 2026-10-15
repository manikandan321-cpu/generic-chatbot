from sentence_transformers import SentenceTransformer


# The embedding model we are using.
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


# We keep the model here after the first load.
_model = None


def get_embedding_model():
    """
    Load the embedding model when needed.
    """

    global _model

    if _model is None:
        _model = SentenceTransformer(
            MODEL_NAME
        )

    return _model


def create_embeddings(
    texts: list[str],
) -> list[list[float]]:
    """
    Convert text into numerical vectors.
    """

    if not texts:
        return []

    model = get_embedding_model()

    embeddings = model.encode(
        texts,
        normalize_embeddings=True,
    )

    return embeddings.tolist()