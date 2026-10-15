from typing import Any


def build_rag_context(
    results: list[dict[str, Any]],
) -> str:
    """
    Convert retrieved knowledge chunks into a clean context
    that can be supplied to the LLM.
    """

    if not results:
        return ""

    context_parts = []

    for index, result in enumerate(
        results,
        start=1,
    ):
        text = result.get("text")

        if not text:
            continue

        source_id = result.get("source_id")
        document_id = result.get("document_id")
        score = result.get("score")

        context_parts.append(
            (
                f"[Knowledge {index}]\n"
                f"Source: {source_id}\n"
                f"Document: {document_id}\n"
                f"Relevance score: {score:.4f}\n"
                f"Content:\n{text}"
            )
        )

    return "\n\n".join(context_parts)