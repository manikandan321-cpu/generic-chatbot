import os
from pathlib import Path

from qdrant_client import QdrantClient


# ============================================================
# Internal Qdrant infrastructure configuration
#
# These values belong to OUR AI deployment.
# They are NOT part of the partner's application configuration.
# ============================================================

QDRANT_MODE = os.getenv("QDRANT_MODE", "local").strip().lower()

QDRANT_LOCAL_PATH = Path(
    os.getenv(
        "QDRANT_LOCAL_PATH",
        "qdrant_storage",
    )
).resolve()

QDRANT_URL = os.getenv("QDRANT_URL")

QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")


def get_qdrant_client() -> QdrantClient:
    """
    Create and return the Qdrant client for this AI deployment.

    Local mode:
        Uses persistent local Qdrant storage.
        Intended for development.

    Server mode:
        Connects to this deployment's dedicated Qdrant server.
        Intended for production.
    """

    if QDRANT_MODE == "local":
        return QdrantClient(
            path=str(QDRANT_LOCAL_PATH),
        )

    if QDRANT_MODE == "server":
        if not QDRANT_URL:
            raise RuntimeError(
                "QDRANT_URL is required when "
                "QDRANT_MODE='server'."
            )

        return QdrantClient(
            url=QDRANT_URL,
            api_key=QDRANT_API_KEY,
        )

    raise RuntimeError(
        f"Unsupported QDRANT_MODE: {QDRANT_MODE!r}. "
        "Expected 'local' or 'server'."
    )