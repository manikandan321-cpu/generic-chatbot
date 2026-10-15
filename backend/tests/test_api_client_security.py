import socket


import pytest

from app.integrations.api_client import _validate_url

@pytest.fixture(autouse=True)
def mock_public_dns(monkeypatch):
    """Keep security tests deterministic without real DNS lookups."""

    def fake_getaddrinfo(
        host,
        port,
        family=0,
        type=0,
        proto=0,
        flags=0,
    ):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("93.184.216.34", port or 443),
            )
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)


def configure_development(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("API_ALLOWED_HOSTS", raising=False)


def test_development_accepts_public_https_without_allowlist(monkeypatch):
    configure_development(monkeypatch)

    url = "https://api.example.com/products"

    assert _validate_url(url) == url


def test_production_requires_api_allowlist(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("API_ALLOWED_HOSTS", raising=False)

    with pytest.raises(ValueError, match="API_ALLOWED_HOSTS"):
        _validate_url("https://api.example.com/products")


def test_production_accepts_allowlisted_host(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_ALLOWED_HOSTS", "api.example.com")

    url = "https://api.example.com/products"

    assert _validate_url(url) == url


def test_production_rejects_host_not_on_allowlist(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_ALLOWED_HOSTS", "api.example.com")

    with pytest.raises(ValueError, match="API_ALLOWED_HOSTS"):
        _validate_url("https://other.example.com/products")


def test_allowlist_supports_an_explicit_non_default_port(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "API_ALLOWED_HOSTS",
        "internal.example.com:8443",
    )

    url = "https://internal.example.com:8443/health"

    assert _validate_url(url) == url


def test_allowlist_enforces_the_configured_port(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_ALLOWED_HOSTS", "api.example.com")

    with pytest.raises(ValueError, match="API_ALLOWED_HOSTS"):
        _validate_url("https://api.example.com:8443/products")


def test_development_allows_loopback_http(monkeypatch):
    configure_development(monkeypatch)

    url = "http://127.0.0.1:8000/health"

    assert _validate_url(url) == url


def test_production_rejects_loopback_even_if_allowlisted(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_ALLOWED_HOSTS", "127.0.0.1:8000")

    with pytest.raises(ValueError, match="Loopback"):
        _validate_url("http://127.0.0.1:8000/health")


@pytest.mark.parametrize(
    "url",
    [
        "https://10.0.0.1/api",
        "https://192.168.1.10/api",
        "https://[fd00::1]/api",
    ],
)
def test_private_ip_literals_require_an_allowlist(monkeypatch, url):
    configure_development(monkeypatch)

    with pytest.raises(ValueError, match="API_ALLOWED_HOSTS"):
        _validate_url(url)


def test_explicitly_allowlisted_private_ip_is_permitted(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_ALLOWED_HOSTS", "10.20.30.40:8443")

    url = "https://10.20.30.40:8443/health"

    assert _validate_url(url) == url


@pytest.mark.parametrize(
    ("url", "allowed_host"),
    [
        (
            "https://169.254.169.254/latest/meta-data/",
            "169.254.169.254",
        ),
        (
            "https://100.100.100.200/latest/meta-data/",
            "100.100.100.200",
        ),
        (
            "https://[fd00:ec2::254]/latest/meta-data/",
            "[fd00:ec2::254]",
        ),
        (
            "https://metadata.google.internal/computeMetadata/v1/",
            "metadata.google.internal",
        ),
    ],
)
def test_metadata_destinations_are_blocked_even_if_allowlisted(
    monkeypatch,
    url,
    allowed_host,
):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_ALLOWED_HOSTS", allowed_host)

    with pytest.raises(ValueError, match="metadata"):
        _validate_url(url)


def test_local_only_dns_name_requires_allowlist(monkeypatch):
    configure_development(monkeypatch)

    with pytest.raises(ValueError, match="allowlist"):
        _validate_url("https://backend.internal/health")


@pytest.mark.parametrize(
    "url",
    [
        "https://127.1/",
        "https://2130706433/",
        "https://0x7f000001/",
    ],
)
def test_ambiguous_numeric_ip_formats_are_rejected(monkeypatch, url):
    configure_development(monkeypatch)

    with pytest.raises(ValueError):
        _validate_url(url)


@pytest.mark.parametrize(
    "allowed_hosts",
    [
        "*",
        "https://api.example.com",
        "api.example.com/path",
        "user@api.example.com",
    ],
)
def test_malformed_allowlist_entries_are_rejected(
    monkeypatch,
    allowed_hosts,
):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("API_ALLOWED_HOSTS", allowed_hosts)

    with pytest.raises(ValueError, match="API_ALLOWED_HOSTS"):
        _validate_url("https://api.example.com/products")


def test_url_whitespace_is_rejected(monkeypatch):
    configure_development(monkeypatch)

    with pytest.raises(ValueError, match="invalid characters"):
        _validate_url("https://api.example.com/bad path")


def test_rejects_allowlisted_hostname_resolving_to_private_ip(
    monkeypatch,
):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_ALLOWED_HOSTS", "api.example.com")

    def private_dns_result(
        host, port, family=0, type=0, proto=0, flags=0
    ):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("10.20.30.40", port or 443),
            )
        ]

    monkeypatch.setattr(socket, "getaddrinfo", private_dns_result)

    with pytest.raises(ValueError):
        _validate_url("https://api.example.com/products")


def test_rejects_hostname_with_mixed_public_and_private_dns_results(
    monkeypatch,
):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_ALLOWED_HOSTS", "api.example.com")

    def mixed_dns_result(
        host, port, family=0, type=0, proto=0, flags=0
    ):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("93.184.216.34", port or 443),
            ),
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("192.168.1.10", port or 443),
            ),
        ]

    monkeypatch.setattr(socket, "getaddrinfo", mixed_dns_result)

    with pytest.raises(ValueError):
        _validate_url("https://api.example.com/products")


def test_rejects_hostname_when_dns_resolution_fails(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_ALLOWED_HOSTS", "api.example.com")

    def failed_dns_lookup(
        host, port, family=0, type=0, proto=0, flags=0
    ):
        raise socket.gaierror("Simulated DNS failure")

    monkeypatch.setattr(socket, "getaddrinfo", failed_dns_lookup)

    with pytest.raises(ValueError):
        _validate_url("https://api.example.com/products")
