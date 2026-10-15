
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import main


client = TestClient(main.app)


def sample_application_configuration():
    """Provide a predictable host configuration for endpoint tests."""
    return {
        "application_id": "test-application",
        "active_version": 1,
        "application_name": "Test assistant",
        "description": "Ask about supported application information.",
        "domains": ["general"],
        "system_instructions": "You are a test assistant.",
        "capabilities": {},
        "knowledge": {"sources": []},
        "api_endpoints": {},
        "allow_knowledge": False,
        "allow_read_only_apis": False,
    }


class FakeAssistantMessage:
    """Simulate a successful response from the language model."""

    def __init__(self, content="Hello! How can I help?"):
        self.content = content
        self.tool_calls = None

    def model_dump(self, exclude_none=True):
        return {
            "role": "assistant",
            "content": self.content,
        }


def fake_llm_client(content="Hello! How can I help?"):
    """Build a mock client without calling the external AI service."""

    message = FakeAssistantMessage(content)

    completion = SimpleNamespace(
        choices=[
            SimpleNamespace(message=message)
        ]
    )

    return SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **kwargs: completion
            )
        )
    )


def test_health_endpoint_returns_ok():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_assistant_content_returns_expected_structure(monkeypatch):
    expected_content = {
        "welcome": {
            "label": "Test assistant",
            "title": "How can I help?",
            "description": "Ask about supported application information.",
            "suggested_questions": [],
        },
        "get_started": {
            "panel_title": "Get Started",
            "subtitle": "Learn what is supported",
            "heading": "Start here",
            "description": "Ask a question in your own words.",
            "steps": [],
            "button_label": "Start chatting",
        },
    }

    monkeypatch.setattr(
        main,
        "_get_application_config",
        sample_application_configuration,
    )

    monkeypatch.setattr(
        main,
        "generate_assistant_content",
        lambda **kwargs: expected_content,
    )

    response = client.get("/assistant-content")

    assert response.status_code == 200
    assert response.json() == expected_content


def test_assistant_content_hides_internal_errors(monkeypatch):
    monkeypatch.setattr(
        main,
        "_get_application_config",
        sample_application_configuration,
    )

    def fail_generation(**kwargs):
        raise RuntimeError("internal-secret-detail")

    monkeypatch.setattr(
        main,
        "generate_assistant_content",
        fail_generation,
    )

    response = client.get("/assistant-content")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Assistant content is temporarily unavailable."
    }
    assert "internal-secret-detail" not in response.text


@pytest.mark.parametrize(
    "payload",
    [
        {"conversation_id": "", "message": "Hello"},
        {"conversation_id": "test", "message": "   "},
        {"conversation_id": "test", "message": ""},
    ],
)
def test_chat_rejects_empty_input(payload):
    response = client.post("/chat", json=payload)

    assert response.status_code == 422


def test_chat_rejects_oversized_message():
    response = client.post(
        "/chat",
        json={
            "conversation_id": "validation-test",
            "message": "a" * 8001,
        },
    )

    assert response.status_code == 422


def test_chat_rejects_oversized_conversation_id():
    response = client.post(
        "/chat",
        json={
            "conversation_id": "c" * 129,
            "message": "Hello",
        },
    )

    assert response.status_code == 422


def test_chat_returns_mocked_ai_response(monkeypatch):
    monkeypatch.setattr(
        main,
        "_get_application_config",
        sample_application_configuration,
    )

    # Knowledge retrieval remains disabled in these endpoint tests.
    monkeypatch.setattr(
        main,
        "_get_knowledge_context",
        lambda application, query: "",
    )

    monkeypatch.setattr(
        main,
        "client",
        fake_llm_client("Hello from the test assistant."),
    )

    response = client.post(
        "/chat",
        json={
            "conversation_id": "endpoint-test-success",
            "message": "Hello",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "conversation_id": "endpoint-test-success",
        "response": "Hello from the test assistant.",
    }

def test_chat_handles_tool_use_failed_when_apis_disabled(monkeypatch):
    monkeypatch.setattr(
        main,
        "_get_application_config",
        sample_application_configuration,
    )

    monkeypatch.setattr(
        main,
        "_get_knowledge_context",
        lambda application, query: "",
    )

    class FakeToolUseFailedError(Exception):
        code = "tool_use_failed"

    def fail_with_tool_use_error(**kwargs):
        # No tools should be exposed when API access is disabled.
        assert "tools" not in kwargs
        assert "tool_choice" not in kwargs

        raise FakeToolUseFailedError(
            "Tool choice is none, but model called a tool"
        )

    fake_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=fail_with_tool_use_error,
            )
        )
    )

    monkeypatch.setattr(main, "BadRequestError", FakeToolUseFailedError)
    monkeypatch.setattr(main, "client", fake_client)

    api_execution_attempts = []

    def unexpected_tool_execution(*args, **kwargs):
        api_execution_attempts.append((args, kwargs))
        raise AssertionError(
            "An API tool must not execute when permission is disabled."
        )

    monkeypatch.setattr(
        main,
        "execute_tool",
        unexpected_tool_execution,
    )

    response = client.post(
        "/chat",
        json={
            "conversation_id": "disabled-tool-provider-error",
            "message": "How much are tomatoes?",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "conversation_id": "disabled-tool-provider-error",
        "response": (
            "I can't retrieve that live information because "
            "API integrations are disabled for this application. "
            "I won't guess the result."
        ),
    }
    assert api_execution_attempts == []



def test_chat_rejects_unregistered_tool_without_executing(monkeypatch):
    configuration = sample_application_configuration()
    configuration["allow_read_only_apis"] = True
    configuration["capabilities"] = {
        "allowed_catalog": {
            "sources": ["api"],
            "description": "Read catalog information",
        }
    }
    configuration["api_endpoints"] = {
        "allowed_catalog": {
            "url": "https://api.example.test/products",
            "method": "GET",
            "operation": "read",
        }
    }

    monkeypatch.setattr(
        main,
        "_get_application_config",
        lambda: configuration,
    )
    monkeypatch.setattr(
        main,
        "_get_knowledge_context",
        lambda application, query: "",
    )

    available_tools = [
        {
            "type": "function",
            "function": {
                "name": "read_allowed_catalog",
                "description": "Read catalog information",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": [],
                },
            },
        }
    ]

    monkeypatch.setattr(
        main,
        "get_available_tools",
        lambda capabilities, endpoints: available_tools,
    )

    registered_tool_call = SimpleNamespace(
        id="call-registered",
        function=SimpleNamespace(
            name="read_allowed_catalog",
            arguments="{}",
        ),
    )

    unregistered_tool_call = SimpleNamespace(
        id="call-unregistered",
        function=SimpleNamespace(
            name="unregistered_tool",
            arguments="{}",
        ),
    )

    assistant_message = SimpleNamespace(
        content=None,
        tool_calls=[
            registered_tool_call,
            unregistered_tool_call,
        ],
    )

    fake_response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=assistant_message,
                finish_reason="tool_calls",
            )
        ]
    )

    fake_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **kwargs: fake_response,
            )
        )
    )

    monkeypatch.setattr(main, "client", fake_client)

    api_execution_attempts = []

    def unexpected_execution(*args, **kwargs):
        api_execution_attempts.append((args, kwargs))
        raise AssertionError(
            "An unregistered tool must never execute."
        )

    monkeypatch.setattr(
        main,
        "execute_tool",
        unexpected_execution,
    )

    response = client.post(
        "/chat",
        json={
            "conversation_id": "unregistered-tool-test",
            "message": "Show me the available products.",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "conversation_id": "unregistered-tool-test",
        "response": (
            "I couldn't safely complete that request because "
            "the requested capability isn't available "
            "for this application."
        ),
    }
    assert api_execution_attempts == []


def test_chat_hides_internal_errors(monkeypatch):
    monkeypatch.setattr(
        main,
        "_get_application_config",
        sample_application_configuration,
    )

def fail_knowledge_context(application, query):
    raise RuntimeError("internal-secret-detail")

    monkeypatch.setattr(
        main,
        "_get_knowledge_context",
        fail_knowledge_context,
    )

    response = client.post(
        "/chat",
        json={
            "conversation_id": "endpoint-test-error",
            "message": "Hello",
        },
    )

    assert response.status_code == 500
    assert response.json() == {
        "detail": "The assistant could not complete the request."
    }
    assert "internal-secret-detail" not in response.text