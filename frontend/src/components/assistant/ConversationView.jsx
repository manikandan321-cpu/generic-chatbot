
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

function ConversationView({ messages, isLoading }) {
    return (
        <div className="conversation">
            {messages.map((item) => (
                <div
                    key={item.id}
                    className={`message-wrapper ${item.role === "user"
                            ? "message-user"
                            : "message-ai"
                        }`}
                >
                    {item.role === "assistant" && (
                        <div className="mini-avatar">✦</div>
                    )}

                    <div
                        className={`chat-bubble ${item.role === "user"
                                ? "user-bubble"
                                : "ai-bubble"
                            }`}
                    >
                        {item.role === "assistant" ? (
                            <div className="markdown-content">
                                <ReactMarkdown
                                    remarkPlugins={[remarkGfm]}
                                    components={{
                                        table: ({ children }) => (
                                            <div className="markdown-table-wrapper">
                                                <table>{children}</table>
                                            </div>
                                        ),
                                    }}
                                >
                                    {item.content || ""}
                                </ReactMarkdown>
                            </div>
                        ) : (
                            item.content
                        )}
                    </div>
                </div>
            ))}

            {isLoading && (
                <div className="message-wrapper message-ai loading-message">
                    <div className="ai-loading">
                        <span className="loading-dot dot-one" />
                        <span className="loading-dot dot-two" />
                        <span className="loading-dot dot-three" />
                        <span className="loading-dot dot-four" />
                        <span className="loading-dot dot-five" />
                    </div>
                </div>
            )}
        </div>
    );
}

export default ConversationView;