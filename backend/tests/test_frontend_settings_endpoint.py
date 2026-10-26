import json

import pytest

from fastapi.testclient import TestClient

from app import main
from app.applications import configuration_client
from app.applications.configuration_client import DEFAULT_FRONTEND_SETTINGS


client = TestClient(main.app)


def test_frontend_settings_endpoint_returns_active_settings(monkeypatch):
    settings = {**DEFAULT_FRONTEND_SETTINGS, "enabled": True, "label": "Chat with us"}
    monkeypatch.setattr(main, "get_active_frontend_settings", lambda: settings)

    response = client.get("/frontend-settings")

    assert response.status_code == 200
    assert response.json()["label"] == "Chat with us"
    assert response.json()["enabled"] is True


def test_frontend_settings_endpoint_falls_back_when_admin_is_unavailable(monkeypatch):
    def unavailable():
        raise RuntimeError("Admin unavailable")

    monkeypatch.setattr(main, "get_active_frontend_settings", unavailable)

    response = client.get("/frontend-settings")

    assert response.status_code == 200
    assert response.json() == DEFAULT_FRONTEND_SETTINGS



def test_configuration_client_accepts_text_only_display_mode(monkeypatch):
    monkeypatch.setenv("ORCHESTRATE_ADMIN_URL", "http://admin.test")
    monkeypatch.setenv("ORCHESTRATE_APPLICATION_ID", "frontend-test-app")
    monkeypatch.setenv("ORCHESTRATE_INTERNAL_API_KEY", "test-key")

    settings = {
        **DEFAULT_FRONTEND_SETTINGS,
        "enabled": True,
        "label": "Support",
        "displayMode": "text-only",
    }

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self):
            return json.dumps({"settings": settings}).encode("utf-8")

    monkeypatch.setattr(configuration_client, "urlopen", lambda request, timeout: FakeResponse())
    result = configuration_client.get_active_frontend_settings()
    assert result["displayMode"] == "text-only"
    assert result["label"] == "Support"



def test_configuration_client_accepts_advanced_frontend_customizations(monkeypatch):
    monkeypatch.setenv("ORCHESTRATE_ADMIN_URL", "http://admin.test")
    monkeypatch.setenv("ORCHESTRATE_APPLICATION_ID", "frontend-advanced-test-app")
    monkeypatch.setenv("ORCHESTRATE_INTERNAL_API_KEY", "test-key")
    settings = {
        **DEFAULT_FRONTEND_SETTINGS,
        "enabled": True,
        "entranceAnimation": "bounce",
        "attentionEffect": "pulse",
        "hoverEffect": "grow",
        "clickEffect": "press",
        "chatWindowAnimation": "slide-up",
        "welcomeBubbleEnabled": True,
        "welcomeMessage": "Ask us anything",
        "welcomeDelaySeconds": 4,
        "notificationDotEnabled": True,
        "position": "bottom-left",
        "horizontalOffset": 30,
        "verticalOffset": 36,
        "mobileSize": 50,
    }

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self):
            return json.dumps({"settings": settings}).encode("utf-8")

    monkeypatch.setattr(configuration_client, "urlopen", lambda request, timeout: FakeResponse())
    result = configuration_client.get_active_frontend_settings()
    assert result["entranceAnimation"] == "bounce"
    assert result["chatWindowAnimation"] == "slide-up"
    assert result["welcomeMessage"] == "Ask us anything"
    assert result["position"] == "bottom-left"
    assert result["mobileSize"] == 50


def test_configuration_client_rejects_unknown_frontend_animation(monkeypatch):
    monkeypatch.setenv("ORCHESTRATE_ADMIN_URL", "http://admin.test")
    monkeypatch.setenv("ORCHESTRATE_APPLICATION_ID", "frontend-invalid-test-app")
    monkeypatch.setenv("ORCHESTRATE_INTERNAL_API_KEY", "test-key")
    settings = {**DEFAULT_FRONTEND_SETTINGS, "entranceAnimation": "explode"}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self):
            return json.dumps({"settings": settings}).encode("utf-8")

    monkeypatch.setattr(configuration_client, "urlopen", lambda request, timeout: FakeResponse())
    with pytest.raises(RuntimeError, match="(?i)invalid"):
        configuration_client.get_active_frontend_settings()
