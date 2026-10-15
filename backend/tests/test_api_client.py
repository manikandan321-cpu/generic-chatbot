
import pytest
import requests
import socket
from contextlib import contextmanager
from app.integrations import api_client
from contextlib import contextmanager

from app.integrations.api_client import (
    MAX_RESPONSE_BYTES,
    call_api,
)

@pytest.fixture(autouse=True)
def use_existing_request_mocks_for_pinned_transport(monkeypatch):
    """Keep existing API tests using their mocked HTTP responses."""

    @contextmanager
    def fake_pinned_request(method, url, pinned_ips, **kwargs):
        assert pinned_ips, "Validated IP addresses are required."

        with api_client.requests.request(
            method=method,
            url=url,
            **kwargs,
        ) as response:
            yield response

    monkeypatch.setattr(
        api_client,
        "pinned_request",
        fake_pinned_request,
    )

@pytest.fixture(autouse=True)
def mock_public_dns(monkeypatch):
    """Use deterministic public DNS results in API-client unit tests."""

    def fake_getaddrinfo(
        host,
        port,
        family=0,
        type=0,
        proto=0,
        flags=0,
    ):
        normalized_host = str(host).lower().rstrip(".")

        resolved_ip = (
            "127.0.0.1"
            if normalized_host == "localhost"
            or normalized_host.endswith(".localhost")
            else "93.184.216.34"
        )

        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                (resolved_ip, port or 443),
            )
        ]

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        fake_getaddrinfo,
    )


class FakeResponse:
    """Minimal HTTP response for isolated unit tests."""

    def __init__(
        self,
        body=b'{"ok": true}',
        status_code=200,
        headers=None,
    ):
        self.body = body
        self.status_code = status_code
        self.headers = headers or {}

    @property
    def ok(self):
        """Match requests.Response.ok behavior."""
        return self.status_code < 400

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def iter_content(self, chunk_size=65536):
        for offset in range(0, len(self.body), chunk_size):
            yield self.body[offset:offset + chunk_size]

@pytest.fixture(autouse=True)
def allow_mock_api_host(monkeypatch):
    """
    Unit tests use a mocked API host.
    Keep this test-only setting separate from the real application allowlist.
    """
    monkeypatch.setenv(
        "API_ALLOWED_HOSTS",
        "api.example.test",
    )


def make_endpoint(**overrides):
    config = {
        "method": "GET",
        "operation": "read",
        "url": "https://api.example.test/products/search",
        "authentication": {"type": "none"},
        "path_params": {},
        "query_params": {"q": "{product_name}"},
        "headers": {},
        "body": {},
    }
    config.update(overrides)
    return config


def test_successful_get_request(monkeypatch):
    response = FakeResponse(
        body=b'{"products": [{"title": "Apple", "price": 1.99}]}'
    )
    captured = {}

    def fake_request(**kwargs):
        captured.update(kwargs)
        return response

    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        fake_request,
    )

    result = call_api(
        make_endpoint(),
        {"product_name": "apple"},
    )

    assert result == {
        "products": [{"title": "Apple", "price": 1.99}]
    }
    assert captured["method"] == "GET"
    assert captured["params"] == {"q": "apple"}
    assert captured["timeout"] == (3.05, 10)
    assert captured["allow_redirects"] is False
    assert captured["stream"] is True


def test_rejects_non_get_method_before_request(monkeypatch):
    def unexpected_request(**kwargs):
        pytest.fail("HTTP request should not have been made")

    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        unexpected_request,
    )

    with pytest.raises(ValueError, match="Only GET"):
        call_api(
            make_endpoint(method="POST"),
            {"product_name": "apple"},
        )


def test_rejects_write_operation(monkeypatch):
    def unexpected_request(**kwargs):
        pytest.fail("HTTP request should not have been made")

    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        unexpected_request,
    )

    with pytest.raises(ValueError, match="Only read operations"):
        call_api(
            make_endpoint(operation="write"),
            {"product_name": "apple"},
        )


def test_rejects_plain_http_external_url(monkeypatch):
    def unexpected_request(**kwargs):
        pytest.fail("HTTP request should not have been made")

    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        unexpected_request,
    )

    with pytest.raises(
        ValueError,
        match="Plain HTTP",
    ):
        call_api(
            make_endpoint(
                url="http://api.example.test/products"
            ),
            {"product_name": "apple"},
        )


def test_rejects_redirect(monkeypatch):
    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        lambda **kwargs: FakeResponse(
            status_code=302,
            headers={
                "Location": "https://other.example.test"
            },
        ),
    )

    with pytest.raises(ValueError, match="redirect"):
        call_api(
            make_endpoint(),
            {"product_name": "apple"},
        )


def test_handles_request_timeout(monkeypatch):
    def raise_timeout(**kwargs):
        raise requests.exceptions.Timeout(
            "simulated timeout"
        )

    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        raise_timeout,
    )

    with pytest.raises(ValueError, match="timed out"):
        call_api(
            make_endpoint(),
            {"product_name": "apple"},
        )


def test_rejects_invalid_json(monkeypatch):
    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        lambda **kwargs: FakeResponse(
            body=b"{invalid json"
        ),
    )

    with pytest.raises(ValueError, match="invalid JSON"):
        call_api(
            make_endpoint(),
            {"product_name": "apple"},
        )


def test_rejects_oversized_response(monkeypatch):
    oversized_body = b"x" * (MAX_RESPONSE_BYTES + 1)

    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        lambda **kwargs: FakeResponse(body=oversized_body),
    )

    with pytest.raises(ValueError, match="too large"):
        call_api(
            make_endpoint(),
            {"product_name": "apple"},
        )


def test_handles_server_error(monkeypatch):
    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        lambda **kwargs: FakeResponse(status_code=503),
    )

    with pytest.raises(
        ValueError,
        match="temporarily unavailable",
    ):
        call_api(
            make_endpoint(),
            {"product_name": "apple"},
        )


@pytest.mark.parametrize(
    ("status_code", "error_message"),
    [
        (401, "rejected authentication"),
        (403, "denied access"),
        (404, "endpoint was not found"),
        (429, "rate limit was reached"),
    ],
)
def test_handles_http_error_status_codes(
    monkeypatch,
    status_code,
    error_message,
):
    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        lambda **kwargs: FakeResponse(
            status_code=status_code
        ),
    )

    with pytest.raises(ValueError, match=error_message):
        call_api(
            make_endpoint(),
            {"product_name": "apple"},
        )


def test_handles_connection_error(monkeypatch):
    def raise_connection_error(**kwargs):
        raise requests.exceptions.ConnectionError(
            "simulated connection failure"
        )

    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        raise_connection_error,
    )

    with pytest.raises(ValueError, match="could not be reached"):
        call_api(
            make_endpoint(),
            {"product_name": "apple"},
        )


def test_rejects_credentials_embedded_in_url(monkeypatch):
    def unexpected_request(**kwargs):
        pytest.fail("HTTP request should not have been made")

    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        unexpected_request,
    )

    endpoint = make_endpoint(
        url="https://user:secret@api.example.test/products"
    )

    with pytest.raises(ValueError, match="Credentials"):
        call_api(
            endpoint,
            {"product_name": "apple"},
        )


def test_rejects_unresolved_url_placeholder(monkeypatch):
    def unexpected_request(**kwargs):
        pytest.fail("HTTP request should not have been made")

    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        unexpected_request,
    )

    endpoint = make_endpoint(
        url="https://api.example.test/products/{product_id}"
    )

    with pytest.raises(ValueError, match="unresolved placeholder"):
        call_api(
            endpoint,
            {"product_name": "apple"},
        )


def test_encodes_path_parameters(monkeypatch):
    captured = {}

    def fake_request(**kwargs):
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(
        "app.integrations.api_client.requests.request",
        fake_request,
    )

    endpoint = make_endpoint(
        url="https://api.example.test/products/{product_id}",
        path_params={"product_id": "{product_id}"},
        query_params={},
    )

    call_api(
        endpoint,
        {"product_id": "apple/green & red"},
    )

    assert (
        captured["url"]
        == "https://api.example.test/products/"
        "apple%2Fgreen%20%26%20red"
    )