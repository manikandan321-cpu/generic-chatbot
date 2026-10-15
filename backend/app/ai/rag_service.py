
from app.knowledge.context_builder import build_rag_context
from app.knowledge.retrieval_service import retrieve_knowledge


def get_rag_context(
    query: str,
    knowledge_set_id: str | None = None,
) -> str:
    """
    Retrieve relevant chunks from one published knowledge set
    and convert them into context for the language model.

    Without an active knowledge-set ID, retrieval is disabled.
    """

    if (
        not isinstance(knowledge_set_id, str)
        or not knowledge_set_id.strip()
    ):
        return ""

    results = retrieve_knowledge(
        query=query,
        knowledge_set_id=knowledge_set_id,
    )

    return build_rag_context(results)
