
function AssistantContentLoader({ variant = "welcome" }) {
    const isGuide = variant === "guide";

    return (
        <div
            className={`assistant-content-loader ${isGuide ? "loader-guide" : "loader-welcome"
                }`}
            role="status"
            aria-label="Loading assistant content"
            aria-busy="true"
        >
            {isGuide ? (
                <>
                    <div className="loader-panel-heading">
                        <div className="skeleton skeleton-back" />

                        <div className="loader-heading-copy">
                            <div className="skeleton skeleton-heading-line" />
                            <div className="skeleton skeleton-subtitle-line" />
                        </div>
                    </div>

                    <div className="skeleton skeleton-guide-icon" />

                    <div className="skeleton skeleton-title-line" />
                    <div className="skeleton skeleton-description-line" />
                    <div className="skeleton skeleton-description-short" />

                    <div className="loader-guide-steps">
                        {[1, 2, 3].map((step) => (
                            <div className="loader-step-card" key={step}>
                                <div className="skeleton skeleton-step-number" />

                                <div className="loader-step-copy">
                                    <div className="skeleton skeleton-step-title" />
                                    <div className="skeleton skeleton-step-description" />
                                </div>
                            </div>
                        ))}
                    </div>

                    <div className="skeleton skeleton-guide-button" />
                </>
            ) : (
                <>
                    <div className="skeleton skeleton-welcome-avatar" />

                    <div className="skeleton skeleton-eyebrow-line" />

                    <div className="skeleton skeleton-welcome-title" />
                    <div className="skeleton skeleton-welcome-title-short" />

                    <div className="loader-welcome-description">
                        <div className="skeleton skeleton-description-line" />
                        <div className="skeleton skeleton-description-line" />
                        <div className="skeleton skeleton-description-short" />
                    </div>

                    <div className="loader-welcome-prompts">
                        {[1, 2, 3].map((item) => (
                            <div className="loader-prompt-card" key={item}>
                                <div className="skeleton skeleton-prompt-text" />
                                <div className="skeleton skeleton-prompt-arrow" />
                            </div>
                        ))}
                    </div>
                </>
            )}
        </div>
    );
}

export default AssistantContentLoader;