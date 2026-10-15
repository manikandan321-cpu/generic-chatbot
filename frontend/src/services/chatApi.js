const API_URL = "http://127.0.0.1:8000/chat";

export async function sendChatMessage({
    conversationId,
    message,
}) {
    const response = await fetch(API_URL, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify({
            conversation_id: conversationId,
            message,
        }),
    });

    if (!response.ok) {
        throw new Error(
            `Request failed with status ${response.status}`
        );
    }

    const data = await response.json();

    if (typeof data.response !== "string") {
        throw new Error(
            "The backend returned an invalid chat response."
        );
    }

    return data.response;
}