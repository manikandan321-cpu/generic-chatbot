
import { useEffect, useState } from "react";
import "./App.css";

import DemoGroceryPage from "./components/host/DemoGroceryPage";
import AssistantLauncher from "./components/assistant/AssistantLauncher";
import AssistantDrawer from "./components/assistant/AssistantDrawer";
import { FrontendAppearanceContext } from "./components/assistant/FrontendAppearanceContext.jsx";

import { sendChatMessage } from "./services/chatApi";
import useChatHistory from "./hooks/useChatHistory";
import useAssistantContent from "./hooks/useAssistantContent";

function App() {
  // Assistant visibility and menu state
  const [isOpen, setIsOpen] = useState(false);
  const [launcherSettings, setLauncherSettings] = useState(null);

  useEffect(() => {
    let cancelled = false;
    fetch("http://127.0.0.1:8000/frontend-settings")
      .then((response) => {
        if (!response.ok) throw new Error("Frontend settings unavailable");
        return response.json();
      })
      .then((settings) => { if (!cancelled) setLauncherSettings(settings); })
      .catch(() => { if (!cancelled) setLauncherSettings(null); });
    return () => { cancelled = true; };
  }, []);
  const [menuOpen, setMenuOpen] = useState(false);
  const [openCycle, setOpenCycle] = useState(0);

  // Message and conversation state
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([]);
  const [isLoading, setIsLoading] = useState(false);

  // Assistant panels
  const [showHistory, setShowHistory] = useState(false);
  const [showGetStarted, setShowGetStarted] =
    useState(false);

  // Load dynamically generated assistant content
  const {
    assistantContent,
    isLoading: assistantContentLoading,
    error: assistantContentError,
    retry: retryAssistantContent,
  } = useAssistantContent(isOpen);

  // Chat history and conversation persistence
  const {
    conversationId,
    history,
    createNewConversation,
    restoreConversation,
    deleteHistoryItem,
  } = useChatHistory(messages);

  // Send a message to the backend
  const sendMessage = async (text = message) => {
    const userMessage = text.trim();

    if (!userMessage || isLoading) {
      return;
    }

    setMessages((previous) => [
      ...previous,
      {
        id: Date.now(),
        role: "user",
        content: userMessage,
      },
    ]);

    setMessage("");
    setIsLoading(true);

    try {
      const assistantResponse = await sendChatMessage({
        conversationId,
        message: userMessage,
      });

      setMessages((previous) => [
        ...previous,
        {
          id: Date.now() + 1,
          role: "assistant",
          content: assistantResponse,
        },
      ]);
    } catch (error) {
      console.error("Chat request error:", error);

      setMessages((previous) => [
        ...previous,
        {
          id: Date.now() + 1,
          role: "assistant",
          content:
            "Sorry, I couldn't connect to the assistant right now.",
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  };

  // Enter sends the message; Shift + Enter adds a line
  const handleKeyDown = (event) => {
    if (
      event.key === "Enter" &&
      !event.shiftKey
    ) {
      event.preventDefault();
      sendMessage();
    }
  };

  // Start a fresh conversation
  const startNewConversation = () => {
    createNewConversation();

    setMessages([]);
    setMessage("");

    setShowHistory(false);
    setShowGetStarted(false);
    setMenuOpen(false);
  };

  // Open chat history
  const openHistory = () => {
    setShowHistory(true);
    setShowGetStarted(false);
    setMenuOpen(false);
  };

  // Open the Get Started panel
  const openGetStarted = () => {
    setShowGetStarted(true);
    setShowHistory(false);
    setMenuOpen(false);
  };

  // Restore a previous conversation
  const loadConversation = (conversation) => {
    const restoredMessages =
      restoreConversation(conversation);

    setMessages(restoredMessages);
    setMessage("");

    setShowHistory(false);
    setShowGetStarted(false);
    setMenuOpen(false);
  };

  // Return to the main assistant conversation area
  const closeInformationPanel = () => {
    setShowHistory(false);
    setShowGetStarted(false);
  };

  return (
    <div className="store-app">
      {/* Host application page */}
      <DemoGroceryPage />

      <FrontendAppearanceContext.Provider value={launcherSettings}>
      {/* Floating assistant launcher */}
      {!isOpen && (
        <AssistantLauncher
          settings={launcherSettings}
          onClick={() => {
            setOpenCycle((previous) => previous + 1);
            setIsOpen(true);
          }}
        />
      )}

      {/* Reusable assistant drawer */}
      <AssistantDrawer
        isOpen={isOpen}
        menuOpen={menuOpen}
        onToggleMenu={() =>
          setMenuOpen((previous) => !previous)
        }
        onClose={() => {
          setIsOpen(false);
          setMenuOpen(false);
        }}
        onOpenHistory={openHistory}
        onNewChat={startNewConversation}
        onGetStarted={openGetStarted}
        showHistory={showHistory}
        history={history}
        conversationId={conversationId}
        onHistoryBack={() => setShowHistory(false)}
        onLoadConversation={loadConversation}
        onDeleteHistoryItem={deleteHistoryItem}
        showGetStarted={showGetStarted}
        onStartChat={closeInformationPanel}
        openCycle={openCycle}
        messages={messages}
        isLoading={isLoading}
        assistantContent={assistantContent}
        assistantContentLoading={assistantContentLoading}
        assistantContentError={assistantContentError}
        onRetryAssistantContent={retryAssistantContent}
        onPromptClick={sendMessage}
        message={message}
        onMessageChange={setMessage}
        onKeyDown={handleKeyDown}
        onSend={() => sendMessage()}

          frontendSettings={launcherSettings}
        />
      </FrontendAppearanceContext.Provider>
    </div>
  );
}

export default App;