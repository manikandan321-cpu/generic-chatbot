import { FrontendBrandLogo } from "./FrontendAppearanceContext.jsx";

import AssistantContentLoader from "./AssistantContentLoader";

function AssistantWelcome({
    assistantContent,
    isLoading,
    error,
    onRetry,
    onPromptClick,
}) {
    const welcome = assistantContent?.welcome;

    // Show the skeleton while content is being loaded.
    if (isLoading && !welcome) {
        return <AssistantContentLoader variant="welcome" />;
    }

    // Handle missing content or a failed request.
    if (!welcome) {
        return (
            <div
                className="assistant-content-status"
                role="status"
            >
                <p>Welcome content is unavailable.</p>

                {error && (
                    <button type="button" onClick={onRetry}>
                        Retry
                    </button>
                )}
            </div>
        );
    }

    return (
        <div className="assistant-welcome">
            <div className="welcome-avatar">
                <div className="welcome-avatar-core">
<FrontendBrandLogo>
                    ✦
                </FrontendBrandLogo>
</div>
            </div>

            <span className="welcome-eyebrow">
                {welcome.label}
            </span>

            <h2 className="welcome-heading">
                {welcome.title}
            </h2>

            <p className="welcome-description">
                {welcome.description}
            </p>

            {Array.isArray(welcome.suggested_questions) &&
                welcome.suggested_questions.length > 0 && (
                    <div className="quick-prompts">
                        {welcome.suggested_questions.map(
                            (prompt, index) => (
                                <button
                                    type="button"
                                    key={`${prompt}-${index}`}
                                    className="quick-prompt"
                                    style={{
                                        animationDelay: `${index * 70}ms`,
                                    }}
                                    onClick={() => onPromptClick(prompt)}
                                >
                                    <span>{prompt}</span>
                                    <span>›</span>
                                </button>
                            )
                        )}
                    </div>
                )}
        </div>
    );
}

export default AssistantWelcome;