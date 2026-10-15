
import { useEffect, useState } from "react";
import { fetchAssistantContent } from "../services/assistantContentApi";

function useAssistantContent(enabled) {
    const [assistantContent, setAssistantContent] = useState(null);
    const [status, setStatus] = useState("idle");
    const [retryCount, setRetryCount] = useState(0);

    useEffect(() => {
        if (!enabled) {
            return;
        }

        const controller = new AbortController();

        async function loadContent() {
            setAssistantContent(null);
            setStatus("loading");

            try {
                const content = await fetchAssistantContent(
                    controller.signal
                );

                if (!controller.signal.aborted) {
                    setAssistantContent(content);
                    setStatus("success");
                }
            } catch (error) {
                if (controller.signal.aborted) {
                    return;
                }

                console.error(
                    "Could not load assistant content:",
                    error
                );

                setAssistantContent(null);
                setStatus("error");
            }
        }

        loadContent();

        return () => controller.abort();
    }, [enabled, retryCount]);

    const retry = () => {
        setRetryCount((previous) => previous + 1);
    };

    return {
        assistantContent,
        isLoading: status === "loading",
        error: status === "error",
        retry,
    };
}

export default useAssistantContent;