import { FrontendBrandLogo } from "./FrontendAppearanceContext.jsx";

function AssistantHeader({
    menuOpen,
    onToggleMenu,
    onClose,
    onOpenHistory,
    onNewChat,
    onGetStarted,
}) {
    return (
        <div className="drawer-header">
            <div className="assistant-brand">
                <div className="assistant-avatar">
<FrontendBrandLogo>
                    <span>✦</span>
                </FrontendBrandLogo>
</div>

                <div>
                    <strong>AI Assistant</strong>
                    <span>Shopping assistant</span>
                </div>
            </div>

            <div className="header-actions">
                <button
                    type="button"
                    className={`menu-button ${menuOpen ? "menu-active" : ""
                        }`}
                    onClick={onToggleMenu}
                    title="Assistant menu"
                    aria-label="Assistant menu"
                    aria-expanded={menuOpen}
                >
                    ⋮
                </button>

                <button
                    type="button"
                    onClick={onClose}
                    title="Close assistant"
                    aria-label="Close assistant"
                >
                    ×
                </button>
            </div>

            {menuOpen && (
                <div className="assistant-menu">
                    <button type="button" onClick={onOpenHistory}>
                        <span className="menu-icon">↺</span>

                        <span>
                            <strong>Chat history</strong>
                            <small>View previous chats</small>
                        </span>
                    </button>

                    <button type="button" onClick={onNewChat}>
                        <span className="menu-icon">＋</span>

                        <span>
                            <strong>New chat</strong>
                            <small>Start a fresh conversation</small>
                        </span>
                    </button>

                    <button type="button" onClick={onGetStarted}>
                        <span className="menu-icon">↗</span>

                        <span>
                            <strong>Get started</strong>
                            <small>Learn how to use the assistant</small>
                        </span>
                    </button>
                </div>
            )}
        </div>
    );
}

export default AssistantHeader;