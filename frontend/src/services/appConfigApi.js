
const API_BASE_URL = "http://127.0.0.1:8000";

export async function fetchApplicationConfig() {
    const response = await fetch(
        `${API_BASE_URL}/app-config`
    );

    if (!response.ok) {
        throw new Error(
            `Failed to load application configuration: ${response.status}`
        );
    }

    return response.json();
}