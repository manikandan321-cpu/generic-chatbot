from app.knowledge.retrieval_service import (
    retrieve_knowledge,
)

from app.knowledge.context_builder import (
    build_rag_context,
)


query = "Which fresh vegetables are available?"


results = retrieve_knowledge(
    query=query,
    top_k=3,
)


context = build_rag_context(
    results
)


print("\nRAG CONTEXT")
print("-----------")

print(context)