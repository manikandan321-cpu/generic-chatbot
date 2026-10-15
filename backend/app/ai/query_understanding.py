import os

from dotenv import load_dotenv
from openai import OpenAI


# ============================================================
# Environment configuration
# ============================================================

load_dotenv()

groq_api_key = os.getenv("GROQ_API_KEY")
groq_model = os.getenv(
    "GROQ_MODEL",
    "openai/gpt-oss-20b",
)

if not groq_api_key:
    raise RuntimeError(
        "GROQ_API_KEY is not configured"
    )


# ============================================================
# Groq client
# ============================================================

client = OpenAI(
    api_key=groq_api_key,
    base_url="https://api.groq.com/openai/v1",
)


# ============================================================
# Query understanding instructions
# ============================================================

QUERY_UNDERSTANDING_INSTRUCTIONS = """
You are a search-query understanding component for a generic AI system.

Your task is to rewrite a user's message into a clear semantic-search
query that preserves the user's intended meaning.

Rules:

1. Do not answer the user's question.
2. Do not add facts that were not present in the user's message.
3. Correct obvious spelling and grammar mistakes when useful.
4. Preserve important product names, service names, quantities,
   attributes, and other meaningful terms.
5. Keep the user's original intent.
6. Expand informal wording only when necessary to make the search
   meaning clearer.
7. Do not assume a specific business domain.
8. Do not add products, services, prices, stock, or other business data.
9. Return only the rewritten search query.
10. If the message is already clear, return a cleaned-up version
    with the same meaning.
"""


def understand_query(
    query: str,
) -> str:
    """
    Convert natural human language into a cleaner semantic-search query.

    The function is generic and does not contain application-specific
    keywords or rules.
    """

    if not isinstance(query, str):
        raise TypeError("Query must be a string.")

    query = query.strip()

    if not query:
        raise ValueError("Query cannot be empty.")

    response = client.chat.completions.create(
        model=groq_model,
        temperature=0,
        messages=[
            {
                "role": "system",
                "content": QUERY_UNDERSTANDING_INSTRUCTIONS,
            },
            {
                "role": "user",
                "content": query,
            },
        ],
    )

    understood_query = (
        response.choices[0].message.content or ""
    ).strip()

    if not understood_query:
        # Safe fallback: use the user's original query.
        return query

    return understood_query