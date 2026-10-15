import sys

from app.knowledge.retrieval_service import retrieve_knowledge


def main():
    if len(sys.argv) < 2:
        print(
            'Usage: python test_retrieval_service.py "your question"'
        )
        return

    query = " ".join(sys.argv[1:])

    results = retrieve_knowledge(
        query=query,
        top_k=3,
    )

    print("\nRETRIEVAL RESULTS")
    print("-----------------")
    print(f"Query: {query}")

    if not results:
        print("\nNo relevant knowledge found.")
        return

    for index, result in enumerate(results, start=1):
        print(f"\nRank {index}")
        print(f"Score: {result['score']:.4f}")
        print(f"Source: {result['source_id']}")
        print(f"Document: {result['document_id']}")
        print(f"Chunk: {result['chunk_index']}")
        print(f"Search query: {result.get('query')}")
        print("Text:")
        print(result["text"])


if __name__ == "__main__":
    main()