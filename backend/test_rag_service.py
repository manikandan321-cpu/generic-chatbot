from app.ai.rag_service import get_rag_context


query = "Which fresh vegetables are available?"

context = get_rag_context(
    query=query,
)

print("\nRAG CONTEXT")
print("-----------")
print(context)
