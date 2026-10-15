
import pytest

from app.security.cors_config import (
    LOCAL_DEVELOPMENT_ORIGINS,
    get_cors_origins,
)


def test_defaults_to_local_origins_in_development(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)

    assert get_cors_origins() == list(
        LOCAL_DEVELOPMENT_ORIGINS
    )


def test_accepts_multiple_explicit_origins(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        "https://shop.example.com,https://app.example.com",
    )

    assert get_cors_origins() == [
        "https://shop.example.com",
        "https://app.example.com",
    ]


def test_production_requires_origins(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)

    with pytest.raises(
        RuntimeError,
        match="must be configured",
    ):
        get_cors_origins()


def test_rejects_wildcard_origin(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*")

    with pytest.raises(RuntimeError, match="wildcards"):
        get_cors_origins()


@pytest.mark.parametrize(
    "origin",
    [
        "https://shop.example.com/",
        "https://shop.example.com/store",
        "https://user:password@shop.example.com",
        "https://shop.example.com?next=elsewhere",
        "https://shop.example.com#section",
    ],
)
def test_rejects_non_origin_urls(monkeypatch, origin):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", origin)

    with pytest.raises(RuntimeError, match="exact origins"):
        get_cors_origins()


def test_production_rejects_plain_http(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        "http://shop.example.com",
    )

    with pytest.raises(RuntimeError, match="HTTPS"):
        get_cors_origins()


def test_development_accepts_local_http_origin(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173",
    )

    assert get_cors_origins() == [
        "http://localhost:5173"
    ]


def test_rejects_duplicate_origins(monkeypatch):
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        "https://shop.example.com,https://shop.example.com",
    )

    with pytest.raises(RuntimeError, match="duplicate"):
        get_cors_origins()