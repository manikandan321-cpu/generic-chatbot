import sys

from app.ai.query_understanding import understand_query


def main():
    if len(sys.argv) < 2:
        print(
            'Usage: python test_query_understanding.py "your query"'
        )
        return

    query = " ".join(sys.argv[1:])

    understood_query = understand_query(
        query
    )

    print("\nQUERY UNDERSTANDING")
    print("-------------------")
    print(f"Original  : {query}")
    print(f"Understood: {understood_query}")


if __name__ == "__main__":
    main()