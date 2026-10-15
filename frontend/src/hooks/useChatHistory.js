import { useCallback, useEffect, useState } from "react";

const HISTORY_STORAGE_KEY = "generic-ai-chat-history";

const ACTIVE_CONVERSATION_KEY =
    "generic-ai-active-conversation";

function createConversationId() {
    if (
        typeof crypto !== "undefined" &&
        crypto.randomUUID
    ) {
        return crypto.randomUUID();
    }

    return `conversation-${Date.now()}`;
}

function readChatHistory() {
    try {
        const saved = localStorage.getItem(
            HISTORY_STORAGE_KEY
        );

        if (!saved) {
            return [];
        }

        const parsed = JSON.parse(saved);

        return Array.isArray(parsed) ? parsed : [];
    } catch {
        return [];
    }
}

function readActiveConversationId() {
    try {
        return (
            sessionStorage.getItem(
                ACTIVE_CONVERSATION_KEY
            ) || createConversationId()
        );
    } catch {
        return createConversationId();
    }
}

function useChatHistory(messages) {
    const [conversationId, setConversationId] =
        useState(readActiveConversationId);

    const [history, setHistory] =
        useState(readChatHistory);

    // Persist the active conversation ID.
    useEffect(() => {
        try {
            sessionStorage.setItem(
                ACTIVE_CONVERSATION_KEY,
                conversationId
            );
        } catch (error) {
            console.warn(
                "Could not save active conversation ID:",
                error
            );
        }
    }, [conversationId]);

    // Persist chat history in local storage.
    useEffect(() => {
        try {
            localStorage.setItem(
                HISTORY_STORAGE_KEY,
                JSON.stringify(history)
            );
        } catch (error) {
            console.warn(
                "Could not save chat history:",
                error
            );
        }
    }, [history]);

    // Save changes to the current conversation.
    useEffect(() => {
        if (!messages.length) {
            return;
        }

        const firstUserMessage = messages.find(
            (item) => item.role === "user"
        );

        const title =
            firstUserMessage?.content || "New conversation";

        const conversation = {
            id: conversationId,
            title:
                title.length > 40
                    ? `${title.slice(0, 40)}...`
                    : title,
            messages,
            updatedAt: Date.now(),
        };

        setHistory((previous) => {
            const existingIndex = previous.findIndex(
                (item) => item.id === conversationId
            );

            if (existingIndex === -1) {
                return [conversation, ...previous];
            }

            const updated = [...previous];

            updated[existingIndex] = conversation;

            updated.sort(
                (a, b) => b.updatedAt - a.updatedAt
            );

            return updated;
        });
    }, [messages, conversationId]);

    // Start a new conversation.
    const createNewConversation = useCallback(() => {
        const newConversationId = createConversationId();

        setConversationId(newConversationId);

        return newConversationId;
    }, []);

    // Restore a selected conversation.
    const restoreConversation = useCallback(
        (conversation) => {
            if (
                !conversation ||
                typeof conversation.id !== "string"
            ) {
                return [];
            }

            setConversationId(conversation.id);

            return Array.isArray(conversation.messages)
                ? conversation.messages
                : [];
        },
        []
    );

    // Delete one conversation from history.
    const deleteHistoryItem = useCallback(
        (conversationIdToDelete) => {
            setHistory((previous) =>
                previous.filter(
                    (item) => item.id !== conversationIdToDelete
                )
            );
        },
        []
    );

    return {
        conversationId,
        history,
        createNewConversation,
        restoreConversation,
        deleteHistoryItem,
    };
}

export default useChatHistory;