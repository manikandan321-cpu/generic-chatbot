
function AssistantLauncher({ onClick }) {
    return (
        <button
            type="button"
            className="ai-launcher"
            onClick={onClick}
            aria-label="Open AI assistant"
        >
            <span className="launcher-glow"></span>

            <span className="launcher-star">
                ✦
            </span>

            <span className="launcher-text">
                Ask AI
            </span>
        </button>
    );
}

export default AssistantLauncher;