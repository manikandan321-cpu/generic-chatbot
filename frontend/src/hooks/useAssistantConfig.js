
import { useEffect, useState } from "react";
import { fetchApplicationConfig } from "../services/appConfigApi";

const DEFAULT_ASSISTANT_UI = {
    assistantLabel: "YOUR SHOPPING ASSISTANT",
    welcomeTitle:
        "How can I make your shopping easier today?",
};

function useAssistantConfig() {
    const [assistantUi, setAssistantUi] = useState(
        DEFAULT_ASSISTANT_UI
    );

    useEffect(() => {
        let isActive = true;

        async function loadConfig() {
            try {
                const config = await fetchApplicationConfig();
                const ui = config?.assistant_ui;

                if (!isActive || !ui) {
                    return;
                }

                setAssistantUi((previous) => ({
                    assistantLabel:
                        typeof ui.assistant_label === "string" &&
                            ui.assistant_label.trim()
                            ? ui.assistant_label
                            : previous.assistantLabel,

                    welcomeTitle:
                        typeof ui.welcome_title === "string" &&
                            ui.welcome_title.trim()
                            ? ui.welcome_title
                            : previous.welcomeTitle,
                }));
            } catch (error) {
                if (isActive) {
                    console.warn(
                        "Could not load application UI configuration; using defaults.",
                        error
                    );
                }
            }
        }

        loadConfig();

        return () => {
            isActive = false;
        };
    }, []);

    return assistantUi;
}

export default useAssistantConfig;