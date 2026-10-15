import pytest
from urllib3.exceptions import NewConnectionError

from app.integrations import safe_http


class FakeSocket:
    def __init__(self, peer_ip):
        self.peer_ip = peer_ip
        self.closed = False

    def getpeername(self):
        return (self.peer_ip, 443)

    def close(self):
        self.closed = True


def test_pinned_https_connection_connects_to_literal_ip_and_keeps_hostname(monkeypatch):
    calls = []
    fake_socket = FakeSocket("93.184.216.34")

    def fake_create_connection(address, timeout, source_address=None, socket_options=None):
        calls.append(address)
        return fake_socket

    monkeypatch.setattr(safe_http, "create_connection", fake_create_connection)
    connection = safe_http._PinnedHTTPSConnection(host="partner.example", port=443)
    connection._pinned_ips = ("93.184.216.34",)

    connected_socket = connection._new_conn()

    assert connected_socket is fake_socket
    assert calls == [("93.184.216.34", 443)]
    assert connection.host == "partner.example"


def test_pinned_connection_rejects_unexpected_peer_ip(monkeypatch):
    fake_socket = FakeSocket("10.0.0.5")
    monkeypatch.setattr(
        safe_http,
        "create_connection",
        lambda *args, **kwargs: fake_socket,
    )
    connection = safe_http._PinnedHTTPSConnection(host="partner.example", port=443)
    connection._pinned_ips = ("93.184.216.34",)

    with pytest.raises(NewConnectionError):
        connection._new_conn()

    assert fake_socket.closed is True


def test_pinned_connection_falls_back_only_to_supplied_addresses(monkeypatch):
    calls = []
    good_socket = FakeSocket("1.1.1.1")

    def fake_create_connection(address, timeout, source_address=None, socket_options=None):
        calls.append(address)
        if address[0] == "93.184.216.34":
            raise OSError("first approved IP unreachable")
        return good_socket

    monkeypatch.setattr(safe_http, "create_connection", fake_create_connection)
    connection = safe_http._PinnedHTTPSConnection(host="partner.example", port=443)
    connection._pinned_ips = ("93.184.216.34", "1.1.1.1")

    assert connection._new_conn() is good_socket
    assert calls == [("93.184.216.34", 443), ("1.1.1.1", 443)]


def test_adapter_pool_preserves_original_host_and_pinned_addresses():
    adapter = safe_http._PinnedHTTPAdapter(("93.184.216.34",))
    try:
        pool = adapter.poolmanager.connection_from_url("https://partner.example/api")
        connection = pool._new_conn()
        assert connection.host == "partner.example"
        assert connection._pinned_ips == ("93.184.216.34",)
    finally:
        adapter.close()


@pytest.mark.parametrize("verify", [False, 0, ""])
def test_pinned_request_rejects_disabled_tls_verification(verify):
    with pytest.raises(
        ValueError,
        match="TLS certificate verification cannot be disabled",
    ):
        with safe_http.pinned_request(
            method="GET",
            url="https://partner.example/",
            pinned_ips=("93.184.216.34",),
            verify=verify,
        ):
            pass

def test_pinned_request_disables_environment_proxy_inheritance(
    monkeypatch,
):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class FakeSession:
        def __init__(self):
            self.trust_env = True
            self.adapters = {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def mount(self, prefix, adapter):
            self.adapters[prefix] = adapter

        def request(self, method, url, **kwargs):
            captured["trust_env"] = self.trust_env
            captured["method"] = method
            captured["url"] = url
            captured["kwargs"] = kwargs
            return FakeResponse()

    monkeypatch.setattr(
        safe_http.requests,
        "Session",
        FakeSession,
    )

    with safe_http.pinned_request(
        method="GET",
        url="https://partner.example/data",
        pinned_ips=("93.184.216.34",),
        timeout=(1, 1),
        stream=True,
    ):
        pass

    assert captured["trust_env"] is False
    assert captured["kwargs"]["allow_redirects"] is False


def test_pinned_request_rejects_explicit_proxy():
    with pytest.raises(
        ValueError,
        match="Proxy requests are not supported",
    ):
        with safe_http.pinned_request(
            method="GET",
            url="https://partner.example/data",
            pinned_ips=("93.184.216.34",),
            proxies={
                "https": "http://proxy.example:8080",
            },
        ):
            pass

def test_pinned_request_rejects_tls_certificate_hostname_mismatch():
    import ssl
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from pathlib import Path

    import requests

    fixture_dir = Path(__file__).parent / "fixtures"
    cert_path = fixture_dir / "tls_wrong_hostname.crt"
    key_path = fixture_dir / "tls_wrong_hostname.key"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)

    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(
            certfile=str(cert_path),
            keyfile=str(key_path),
        )
        server.socket = context.wrap_socket(
            server.socket,
            server_side=True,
        )

        thread = threading.Thread(
            target=server.serve_forever,
            daemon=True,
        )
        thread.start()

        try:
            url = f"https://localhost:{server.server_port}/"

            with pytest.raises(requests.exceptions.SSLError) as exc_info:
                with safe_http.pinned_request(
                    method="GET",
                    url=url,
                    pinned_ips=("127.0.0.1",),
                    verify=str(cert_path),
                    timeout=(2, 2),
                    stream=True,
                ):
                    pass

            error = str(exc_info.value).lower()
            assert "localhost" in error
            assert (
                "hostname" in error
                or "not valid for" in error
                or "doesn't match" in error
                or "does not match" in error
            )
        finally:
            server.shutdown()
            thread.join(timeout=2)
    finally:
        server.server_close()
