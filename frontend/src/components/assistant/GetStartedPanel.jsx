import { FrontendBrandLogo } from "./FrontendAppearanceContext.jsx";

import AssistantContentLoader from "./AssistantContentLoader";

function GetStartedPanel({
    assistantContent,
    isLoading,
    error,
    onRetry,
    onStartChat,
}) {
    const guide = assistantContent?.get_started;

    // Show the skeleton while guidance is being loaded.
    if (isLoading && !guide) {
        return <AssistantContentLoader variant="guide" />;
    }

    // Handle missing content or a failed request.
    if (!guide) {
        return (
            <div
                className="assistant-content-status"
                role="status"
            >
                <p>Assistant guidance is unavailable.</p>

                {error && (
                    <button type="button" onClick={onRetry}>
                        Retry
                    </button>
                )}
            </div>
        );
    }

    return (
        <div className="get-started-panel">
            <div className="panel-heading">
                <button
                    type="button"
                    className="back-button"
                    onClick={onStartChat}
                    aria-label="Back to chat"
                >
                    ←
                </button>

                <div>
                    <strong>{guide.panel_title}</strong>
                    <span>{guide.subtitle}</span>
                </div>
            </div>

            <div className="get-started-hero">
                <div className="large-assistant-icon">
<FrontendBrandLogo>
                    ✦
                </FrontendBrandLogo>
</div>

                <h2>{guide.heading}</h2>

                <p>{guide.description}</p>
            </div>

            {Array.isArray(guide.steps) &&
                guide.steps.length > 0 && (
                    <div className="started-items">
                        {guide.steps.map((step, index) => (
                            <div key={`${step.title}-${index}`}>
                                <span>{index + 1}</span>

                                <div>
                                    <strong>{step.title}</strong>
                                    <p>{step.description}</p>
                                </div>
                            </div>
                        ))}
                    </div>
                )}

            <button
                type="button"
                className="start-chat-button"
                onClick={onStartChat}
            >
                {guide.button_label}
                <span>→</span>
            </button>
        </div>
    );
}

export default GetStartedPanel;