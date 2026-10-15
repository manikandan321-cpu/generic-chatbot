# ============================================================
# Internal RAG configuration
#
# These settings belong to our Generic AI system.
# They are NOT partner application configuration.
# ============================================================

# Minimum cosine similarity required for a chunk
# to be considered relevant enough for RAG.
RETRIEVAL_SCORE_THRESHOLD = 0.45

# Maximum number of candidate chunks requested from Qdrant.
RETRIEVAL_TOP_K = 5