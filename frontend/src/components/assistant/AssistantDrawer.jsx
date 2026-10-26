
import AssistantHeader from "./AssistantHeader";
import AssistantWelcome from "./AssistantWelcome";
import ConversationView from "./ConversationView";
import ChatHistoryPanel from "./ChatHistoryPanel";
import GetStartedPanel from "./GetStartedPanel";
import ChatComposer from "./ChatComposer";

function AssistantDrawer({
    isOpen,
    menuOpen,
    onToggleMenu,
    onClose,
    onOpenHistory,
    onNewChat,
    onGetStarted,

    showHistory,
    history,
    conversationId,
    onHistoryBack,
    onLoadConversation,
    onDeleteHistoryItem,

    showGetStarted,
    onStartChat,

    openCycle,
    messages,
    isLoading,

    onPromptClick,

    message,
    onMessageChange,
    onKeyDown,
    onSend,

    assistantContent,
    assistantContentLoading,
    assistantContentError,
    onRetryAssistantContent,
  frontendSettings,}) {
    return (
        <aside
            className={`ai-drawer ${isOpen ? "drawer-open" : ""
                }`}

      data-chat-animation={frontendSettings?.chatWindowAnimation || "none"}
      data-widget-position={frontendSettings?.position || "bottom-right"}
    >
            <AssistantHeader
                menuOpen={menuOpen}
                onToggleMenu={onToggleMenu}
                onClose={onClose}
                onOpenHistory={onOpenHistory}
                onNewChat={onNewChat}
                onGetStarted={onGetStarted}
            />

            <div className="drawer-body">
                {showHistory ? (
                    <ChatHistoryPanel
                        history={history}
                        conversationId={conversationId}
                        onBack={onHistoryBack}
                        onLoadConversation={onLoadConversation}
                        onDeleteConversation={onDeleteHistoryItem}
                    />
                ) : showGetStarted ? (
                    <GetStartedPanel
                        assistantContent={assistantContent}
                        isLoading={assistantContentLoading}
                        error={assistantContentError}
                        onRetry={onRetryAssistantContent}
                        onStartChat={onStartChat}
                    />
                ) : messages.length === 0 ? (
                    <AssistantWelcome
                        key={`welcome-${openCycle}`}
                        assistantContent={assistantContent}
                        isLoading={assistantContentLoading}
                        error={assistantContentError}
                        onRetry={onRetryAssistantContent}
                        onPromptClick={onPromptClick}
                    />
                ) : (
                    <ConversationView
                        messages={messages}
                        isLoading={isLoading}
                    />
                )}
            </div>

            <ChatComposer
                message={message}
                onMessageChange={onMessageChange}
                onKeyDown={onKeyDown}
                isLoading={isLoading}
                onSend={onSend}
            />
        </aside>
    );
}

export default AssistantDrawer;