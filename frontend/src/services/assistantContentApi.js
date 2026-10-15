
const API_BASE_URL = "http://127.0.0.1:8000";

export async function fetchAssistantContent(signal) {
    const response = await fetch(
        `${API_BASE_URL}/assistant-content`,
        {
            method: "GET",
            cache: "no-store",
            signal,
        }
    );

    if (!response.ok) {
        throw new Error(
            `Assistant content request failed: ${response.status}`
        );
    }

    const data = await response.json();

    const hasText = (value) =>
        typeof value === "string" && value.trim().length > 0;

    if (
        !data?.welcome ||
        !hasText(data.welcome.label) ||
        !hasText(data.welcome.title) ||
        !hasText(data.welcome.description) ||
        !Array.isArray(data.welcome.suggested_questions) ||
        !data.welcome.suggested_questions.every(hasText)
    ) {
        throw new Error("Invalid welcome content response.");
    }

    const guide = data.get_started;

    if (
        !guide ||
        !hasText(guide.panel_title) ||
        !hasText(guide.subtitle) ||
        !hasText(guide.heading) ||
        !hasText(guide.description) ||
        !hasText(guide.button_label) ||
        !Array.isArray(guide.steps) ||
        !guide.steps.every(
            (step) =>
                hasText(step.title) &&
                hasText(step.description)
        )
    ) {
        throw new Error("Invalid Get Started content response.");
    }

    return data;
}