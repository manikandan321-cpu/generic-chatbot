from pathlib import Path
from io import BytesIO
import pytest
import requests
import socket
from contextlib import contextmanager

from app.knowledge import loader

@pytest.fixture(autouse=True)
def use_existing_get_mocks_for_pinned_transport(monkeypatch):
    """Keep knowledge-loader tests using mocked GET responses."""

    @contextmanager
    def fake_pinned_request(method, url, pinned_ips, **kwargs):
        assert method == "GET"
        assert pinned_ips

        with loader.requests.get(url, **kwargs) as response:
            yield response

    monkeypatch.setattr(
        loader,
        "pinned_request",
        fake_pinned_request,
    )

@pytest.fixture(autouse=True)
def mock_public_dns(monkeypatch):
    """Keep knowledge-loader URL tests independent of real DNS."""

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
    def __init__(self, status_code=200, headers=None, chunks=None, encoding="utf-8"):
        self.status_code = status_code
        self.headers = headers or {"Content-Type": "text/plain; charset=utf-8"}
        self.chunks = chunks if chunks is not None else [b"Knowledge text"]
        self.encoding = encoding

    @property
    def ok(self):
        return 200 <= self.status_code < 400

    def iter_content(self, chunk_size):
        yield from self.chunks

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


def set_development(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("API_ALLOWED_HOSTS", raising=False)


def test_load_url_extracts_html_text(monkeypatch):
    set_development(monkeypatch)
    monkeypatch.setattr(
        loader.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(
            headers={"Content-Type": "text/html; charset=utf-8"},
            chunks=[b"<html><body><h1>Store</h1><p>Open today</p></body></html>"],
        ),
    )

    assert loader.load_url("https://shop.example.com") == "Store\nOpen today"


def test_load_url_returns_plain_text(monkeypatch):
    set_development(monkeypatch)
    monkeypatch.setattr(
        loader.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(chunks=[b"Store hours: 9 to 5"]),
    )

    assert loader.load_url("https://shop.example.com/hours") == "Store hours: 9 to 5"


def test_url_request_uses_timeout_streaming_and_disables_redirects(monkeypatch):
    set_development(monkeypatch)
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(loader.requests, "get", fake_get)
    loader.load_url("https://shop.example.com/knowledge")

    assert captured["timeout"] == loader.KNOWLEDGE_REQUEST_TIMEOUT
    assert captured["allow_redirects"] is False
    assert captured["stream"] is True


def test_load_url_rejects_unsafe_private_destination_before_request(monkeypatch):
    set_development(monkeypatch)
    called = False

    def fake_get(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("Unsafe destinations must be rejected first")

    monkeypatch.setattr(loader.requests, "get", fake_get)

    with pytest.raises(ValueError):
        loader.load_url("https://10.0.0.1/secret")

    assert called is False


def test_load_url_rejects_redirect(monkeypatch):
    set_development(monkeypatch)
    monkeypatch.setattr(
        loader.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(
            status_code=302,
            headers={"Location": "https://other.example.com"},
        ),
    )

    with pytest.raises(ValueError, match="redirect"):
        loader.load_url("https://shop.example.com")


def test_load_url_rejects_http_error(monkeypatch):
    set_development(monkeypatch)
    monkeypatch.setattr(
        loader.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(status_code=503),
    )

    with pytest.raises(ValueError, match="HTTP 503"):
        loader.load_url("https://shop.example.com")


def test_load_url_rejects_non_text_content_type(monkeypatch):
    set_development(monkeypatch)
    monkeypatch.setattr(
        loader.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(
            headers={"Content-Type": "application/octet-stream"},
        ),
    )

    with pytest.raises(ValueError, match="text content type"):
        loader.load_url("https://shop.example.com/file")


def test_load_url_rejects_oversized_declared_content_length(monkeypatch):
    set_development(monkeypatch)
    monkeypatch.setattr(
        loader.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(
            headers={
                "Content-Type": "text/plain",
                "Content-Length": str(loader.MAX_KNOWLEDGE_BYTES + 1),
            },
        ),
    )

    with pytest.raises(ValueError, match="too large"):
        loader.load_url("https://shop.example.com/large")


def test_load_url_rejects_oversized_stream_even_without_content_length(monkeypatch):
    set_development(monkeypatch)
    oversized = b"x" * (loader.MAX_KNOWLEDGE_BYTES + 1)
    monkeypatch.setattr(
        loader.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(
            headers={"Content-Type": "text/plain"},
            chunks=[oversized],
        ),
    )

    with pytest.raises(ValueError, match="too large"):
        loader.load_url("https://shop.example.com/large")


def test_load_url_rejects_empty_response(monkeypatch):
    set_development(monkeypatch)
    monkeypatch.setattr(
        loader.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(chunks=[]),
    )

    with pytest.raises(ValueError, match="empty response"):
        loader.load_url("https://shop.example.com/empty")


def test_load_file_accepts_file_inside_knowledge_folder(tmp_path, monkeypatch):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    (knowledge_dir / "guide.md").write_text("Product guide", encoding="utf-8")
    monkeypatch.setattr(loader, "_get_project_root", lambda: tmp_path)

    assert loader.load_file("knowledge/guide.md") == "Product guide"


def test_load_file_rejects_path_traversal(tmp_path, monkeypatch):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    (tmp_path / ".env").write_text("SECRET=value", encoding="utf-8")
    monkeypatch.setattr(loader, "_get_project_root", lambda: tmp_path)

    with pytest.raises(ValueError, match="inside the knowledge folder"):
        loader.load_file("../.env")


def test_load_file_rejects_absolute_path(tmp_path, monkeypatch):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    target = knowledge_dir / "guide.md"
    target.write_text("Product guide", encoding="utf-8")
    monkeypatch.setattr(loader, "_get_project_root", lambda: tmp_path)

    with pytest.raises(ValueError, match="inside the knowledge folder"):
        loader.load_file(str(target))


def test_load_file_rejects_oversized_file(tmp_path, monkeypatch):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    (knowledge_dir / "large.md").write_bytes(
        b"x" * (loader.MAX_KNOWLEDGE_BYTES + 1)
    )
    monkeypatch.setattr(loader, "_get_project_root", lambda: tmp_path)

    with pytest.raises(ValueError, match="too large"):
        loader.load_file("knowledge/large.md")


def test_load_file_reports_missing_file(tmp_path, monkeypatch):
    (tmp_path / "knowledge").mkdir()
    monkeypatch.setattr(loader, "_get_project_root", lambda: tmp_path)

    with pytest.raises(FileNotFoundError):
        loader.load_file("knowledge/missing.md")


def test_load_source_rejects_invalid_capabilities():
    with pytest.raises(ValueError, match="capabilities"):
        loader.load_source(
            {
                "id": "guide",
                "type": "file",
                "location": "knowledge/guide.md",
                "capabilities": "product_information",
            }
        )


def test_load_knowledge_sources_requires_a_list():
    with pytest.raises(ValueError, match="list"):
        loader.load_knowledge_sources({"sources": {"unexpected": "mapping"}})



def test_load_file_extracts_pdf_text(tmp_path, monkeypatch):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    (knowledge_dir / "guide.pdf").write_bytes(b"fake pdf bytes")

    class FakePage:
        def extract_text(self):
            return "Product guide\nOpening hours"

    class FakePdfReader:
        def __init__(self, stream):
            self.is_encrypted = False
            self.pages = [FakePage()]

    monkeypatch.setattr(loader, "_get_project_root", lambda: tmp_path)
    monkeypatch.setattr(loader, "PdfReader", FakePdfReader)

    assert loader.load_file("knowledge/guide.pdf") == (
        "Product guide\nOpening hours"
    )


def test_load_file_rejects_encrypted_pdf(tmp_path, monkeypatch):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    (knowledge_dir / "encrypted.pdf").write_bytes(b"fake pdf bytes")

    class FakePdfReader:
        def __init__(self, stream):
            self.is_encrypted = True

    monkeypatch.setattr(loader, "_get_project_root", lambda: tmp_path)
    monkeypatch.setattr(loader, "PdfReader", FakePdfReader)

    with pytest.raises(ValueError, match="Encrypted PDF"):
        loader.load_file("knowledge/encrypted.pdf")


def test_load_file_extracts_docx_paragraphs_and_tables(
    tmp_path,
    monkeypatch,
):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()

    document = loader.DocxDocument()
    document.add_paragraph("Product guide")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Opening"
    table.cell(0, 1).text = "9 AM"

    buffer = BytesIO()
    document.save(buffer)

    (knowledge_dir / "guide.docx").write_bytes(buffer.getvalue())

    monkeypatch.setattr(loader, "_get_project_root", lambda: tmp_path)

    result = loader.load_file("knowledge/guide.docx")

    assert "Product guide" in result
    assert "Opening | 9 AM" in result


def test_load_file_rejects_legacy_doc_format(tmp_path, monkeypatch):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    (knowledge_dir / "legacy.doc").write_bytes(b"legacy document")

    monkeypatch.setattr(loader, "_get_project_root", lambda: tmp_path)

    with pytest.raises(ValueError, match="PDF, TXT, MD and DOCX"):
        loader.load_file("knowledge/legacy.doc")


def test_load_file_rejects_non_utf8_text(tmp_path, monkeypatch):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    (knowledge_dir / "invalid.txt").write_bytes(b"\xff\xfe\xfa")

    monkeypatch.setattr(loader, "_get_project_root", lambda: tmp_path)

    with pytest.raises(ValueError, match="UTF-8"):
        loader.load_file("knowledge/invalid.txt")