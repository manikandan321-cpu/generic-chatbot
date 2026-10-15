
function ChatComposer({
    message,
    onMessageChange,
    onKeyDown,
    isLoading,
    onSend,
}) {
    return (
        <div className="drawer-footer">
            <div className="composer">
                <textarea
                    value={message}
                    onChange={(event) =>
                        onMessageChange(event.target.value)
                    }
                    onKeyDown={onKeyDown}
                    disabled={isLoading}
                    rows={1}
                    placeholder="Ask the AI assistant..."
                    aria-label="Message to AI assistant"
                />

                {message.trim() && !isLoading && (
                    <button
                        type="button"
                        className="composer-send-button"
                        onClick={onSend}
                        aria-label="Send"
                    >
                        ↑
                    </button>
                )}
            </div>
        </div>
    );
}

export default ChatComposer;