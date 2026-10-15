
function ChatHistoryPanel({
    history,
    conversationId,
    onBack,
    onLoadConversation,
    onDeleteConversation,
}) {
    return (
        <div className="history-panel">
            <div className="panel-heading">
                <button
                    type="button"
                    className="back-button"
                    onClick={onBack}
                    aria-label="Back"
                >
                    ←
                </button>

                <div>
                    <strong>Chat history</strong>
                    <span>Your previous conversations</span>
                </div>
            </div>

            {history.length === 0 ? (
                <div className="empty-history">
                    <div>↺</div>

                    <strong>No chat history yet</strong>

                    <p>Your conversations will appear here.</p>
                </div>
            ) : (
                <div className="history-list">
                    {history.map((conversation) => (
                        <div
                            className={`history-item ${conversation.id === conversationId
                                    ? "history-active"
                                    : ""
                                }`}
                            key={conversation.id}
                        >
                            <button
                                type="button"
                                className="history-main"
                                onClick={() =>
                                    onLoadConversation(conversation)
                                }
                            >
                                <span className="history-icon">✦</span>

                                <span className="history-text">
                                    <strong>{conversation.title}</strong>

                                    <small>
                                        {new Date(
                                            conversation.updatedAt
                                        ).toLocaleString()}
                                    </small>
                                </span>
                            </button>

                            <button
                                type="button"
                                className="history-delete"
                                onClick={() =>
                                    onDeleteConversation(conversation.id)
                                }
                                title="Delete conversation"
                                aria-label={`Delete ${conversation.title}`}
                            >
                                ×
                            </button>
                        </div>
                    ))}
                </div>
            )}
        </div>
    );
}

export default ChatHistoryPanel;