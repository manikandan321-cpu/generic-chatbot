
import pytest

from app.integrations.auth import apply_authentication


def test_no_authentication_preserves_headers_without_mutating_input():
    original = {"Accept": "application/json"}

    result = apply_authentication(
        original,
        {"type": "none"},
    )

    assert result == original
    assert result is not original
    assert "Authorization" not in original


def test_bearer_authentication(monkeypatch):
    monkeypatch.setenv("TEST_API_TOKEN", "test-token")

    result = apply_authentication(
        {"Accept": "application/json"},
        {
            "type": "bearer",
            "secret_env": "TEST_API_TOKEN",
        },
    )

    assert result["Authorization"] == "Bearer test-token"


def test_api_key_authentication(monkeypatch):
    monkeypatch.setenv("TEST_API_KEY", "test-api-key")

    result = apply_authentication(
        {},
        {
            "type": "api_key",
            "secret_env": "TEST_API_KEY",
            "header_name": "X-API-Key",
        },
    )

    assert result["X-API-Key"] == "test-api-key"


def test_missing_credential_is_rejected(monkeypatch):
    monkeypatch.delenv("MISSING_TEST_TOKEN", raising=False)

    with pytest.raises(ValueError, match="not configured"):
        apply_authentication(
            {},
            {
                "type": "bearer",
                "secret_env": "MISSING_TEST_TOKEN",
            },
        )


def test_unsupported_authentication_type_is_rejected():
    with pytest.raises(ValueError, match="Unsupported"):
        apply_authentication(
            {},
            {"type": "basic"},
        )


def test_invalid_api_key_header_name_is_rejected(monkeypatch):
    monkeypatch.setenv("TEST_API_KEY", "test-api-key")

    with pytest.raises(ValueError, match="header name"):
        apply_authentication(
            {},
            {
                "type": "api_key",
                "secret_env": "TEST_API_KEY",
                "header_name": "X-API-Key\r\nInjected: value",
            },
        )


def test_invalid_environment_variable_name_is_rejected():
    with pytest.raises(ValueError, match="environment variable"):
        apply_authentication(
            {},
            {
                "type": "bearer",
                "secret_env": "INVALID-NAME",
            },
        )


def test_invalid_authentication_configuration_is_rejected():
    with pytest.raises(ValueError, match="must be a dictionary"):
        apply_authentication({}, None)