from html.parser import HTMLParser
from pathlib import Path
import logging
from app.integrations.safe_http import pinned_request
from io import BytesIO
from zipfile import BadZipFile, ZipFile

from docx import Document as DocxDocument
from pypdf import PdfReader
import requests

from app.integrations.api_client import _validate_url


logger = logging.getLogger(__name__)

KNOWLEDGE_REQUEST_TIMEOUT = (3.05, 10)
MAX_KNOWLEDGE_BYTES = 2_000_000
KNOWLEDGE_CHUNK_SIZE = 64 * 1024

# Document extraction limits.
MAX_PDF_PAGES = 500
MAX_DOCX_UNCOMPRESSED_BYTES = 8_000_000
MAX_EXTRACTED_TEXT_CHARS = 2_000_000

ALLOWED_TEXT_CONTENT_TYPES = {
    "application/json",
    "application/xhtml+xml",
}


class HTMLTextExtractor(HTMLParser):
    """Convert simple HTML content into plain text."""

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data: str):
        text = data.strip()
        if text:
            self.parts.append(text)

    def get_text(self) -> str:
        return "\n".join(self.parts)


def _get_project_root() -> Path:
    """Return the backend project root."""
    return Path(__file__).resolve().parents[2]


def _extract_pdf_text(content: bytes) -> str:
    """Extract bounded text from a PDF document."""
    try:
        reader = PdfReader(BytesIO(content))
    except Exception as exc:
        raise ValueError("The PDF document could not be read.") from exc

    if reader.is_encrypted:
        raise ValueError("Encrypted PDF documents are not supported.")

    try:
        pages = reader.pages
        page_count = len(pages)
    except Exception as exc:
        raise ValueError("The PDF document could not be read.") from exc

    if page_count > MAX_PDF_PAGES:
        raise ValueError(
            f"PDF documents may contain at most {MAX_PDF_PAGES} pages."
        )

    parts = []
    total_chars = 0

    for page in pages:
        try:
            page_text = page.extract_text() or ""
        except Exception as exc:
            raise ValueError(
                "Text could not be extracted from the PDF document."
            ) from exc

        total_chars += len(page_text)

        if total_chars > MAX_EXTRACTED_TEXT_CHARS:
            raise ValueError("The extracted PDF text is too large.")

        if page_text.strip():
            parts.append(page_text.strip())

    text = "\n".join(parts).strip()

    if not text:
        raise ValueError(
            "The PDF contains no extractable text. "
            "Scanned documents requiring OCR are not supported."
        )

    return text


def _extract_docx_text(content: bytes) -> str:
    """Extract bounded text from a DOCX document."""
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            entry_names = {entry.filename for entry in entries}

            if (
                "[Content_Types].xml" not in entry_names
                or "word/document.xml" not in entry_names
            ):
                raise ValueError("The DOCX document is invalid.")

            expanded_size = sum(entry.file_size for entry in entries)

            if expanded_size > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise ValueError(
                    "The expanded DOCX document is too large."
                )

    except ValueError:
        raise
    except (BadZipFile, OSError, RuntimeError) as exc:
        raise ValueError("The DOCX document could not be read.") from exc

    try:
        document = DocxDocument(BytesIO(content))
    except Exception as exc:
        raise ValueError("The DOCX document could not be read.") from exc

    parts = []
    total_chars = 0

    def add_text(value: str) -> None:
        nonlocal total_chars

        value = value.strip()

        if not value:
            return

        total_chars += len(value)

        if total_chars > MAX_EXTRACTED_TEXT_CHARS:
            raise ValueError("The extracted DOCX text is too large.")

        parts.append(value)

    for paragraph in document.paragraphs:
        add_text(paragraph.text)

    for table in document.tables:
        for row in table.rows:
            row_text = " | ".join(
                cell.text.strip()
                for cell in row.cells
                if cell.text.strip()
            )
            add_text(row_text)

    text = "\n".join(parts).strip()

    if not text:
        raise ValueError(
            "The DOCX document contains no extractable text."
        )

    return text



def load_file(location: str) -> str:
    """Load and extract a supported document inside the knowledge folder."""
    if not isinstance(location, str) or not location.strip():
        raise ValueError("The knowledge file location is invalid.")

    root = _get_project_root().resolve()
    knowledge_root = (root / "knowledge").resolve()
    configured_path = Path(location)

    if configured_path.is_absolute():
        raise ValueError(
            "Knowledge files must use paths inside the knowledge folder."
        )

    try:
        file_path = (root / configured_path).resolve()
        file_path.relative_to(knowledge_root)
    except (OSError, RuntimeError, ValueError) as exc:
        raise ValueError(
            "Knowledge files must be located inside the knowledge folder."
        ) from exc

    if not file_path.exists():
        raise FileNotFoundError(
            "The configured knowledge file was not found."
        )

    if not file_path.is_file():
        raise ValueError(
            "The configured knowledge source is not a file."
        )

    suffix = file_path.suffix.lower()

    supported_extensions = {".txt", ".md", ".pdf", ".docx"}

    if suffix not in supported_extensions:
        raise ValueError(
            "Unsupported knowledge file type. "
            "Supported formats are PDF, TXT, MD and DOCX."
        )

    try:
        file_size = file_path.stat().st_size
    except OSError as exc:
        raise ValueError(
            "The configured knowledge file could not be read."
        ) from exc

    if file_size > MAX_KNOWLEDGE_BYTES:
        raise ValueError("The knowledge file is too large.")

    try:
        content = file_path.read_bytes()
    except OSError as exc:
        raise ValueError(
            "The configured knowledge file could not be read."
        ) from exc

    # Recheck the actual bytes in case the file changed after stat().
    if len(content) > MAX_KNOWLEDGE_BYTES:
        raise ValueError("The knowledge file is too large.")

    if suffix in {".txt", ".md"}:
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(
                "Text files must contain UTF-8 content."
            ) from exc

    if suffix == ".pdf":
        return _extract_pdf_text(content)

    if suffix == ".docx":
        return _extract_docx_text(content)

    # Defensive fallback if supported formats change in the future.
    raise ValueError("Unsupported knowledge file type.")


def _read_bounded_response(response) -> str:
    """Read a bounded textual HTTP response and decode it safely."""
    content_length = response.headers.get("Content-Length")

    if content_length is not None:
        try:
            declared_length = int(content_length)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "The knowledge source returned an invalid Content-Length."
            ) from exc

        if declared_length < 0:
            raise ValueError(
                "The knowledge source returned an invalid Content-Length."
            )

        if declared_length > MAX_KNOWLEDGE_BYTES:
            raise ValueError("The knowledge source response is too large.")

    content = bytearray()

    for chunk in response.iter_content(chunk_size=KNOWLEDGE_CHUNK_SIZE):
        if not chunk:
            continue

        if len(content) + len(chunk) > MAX_KNOWLEDGE_BYTES:
            raise ValueError("The knowledge source response is too large.")

        content.extend(chunk)

    if not content:
        raise ValueError("The knowledge source returned an empty response.")

    encoding = getattr(response, "encoding", None) or "utf-8"
    try:
        return bytes(content).decode(encoding)
    except (LookupError, UnicodeDecodeError) as exc:
        raise ValueError(
            "The knowledge source response could not be decoded as text."
        ) from exc


def load_url(location: str) -> str:
    """Load a bounded text response from a validated website URL.

    URL validation uses the same destination policy as configured API calls.
    In production, approved destinations must be listed in API_ALLOWED_HOSTS.
    Redirects are disabled so a trusted URL cannot redirect the request to
    an unapproved destination.
    """
    url, pinned_ips = _validate_url(
    location,
    include_pinned_ips=True,
)

    try:
        with pinned_request(
            method="GET",
            url=url,
            pinned_ips=pinned_ips,
            timeout=KNOWLEDGE_REQUEST_TIMEOUT,
            allow_redirects=False,
            stream=True,
        ) as response:
            if 300 <= response.status_code < 400:
                raise ValueError(
                    "The knowledge source returned a redirect, which is not allowed."
                )

            if not response.ok:
                raise ValueError(
                    f"The knowledge source returned HTTP {response.status_code}."
                )

            content_type = response.headers.get("Content-Type", "")
            content_type = content_type.split(";", 1)[0].strip().lower()

            is_text = (
                content_type.startswith("text/")
                or content_type in ALLOWED_TEXT_CONTENT_TYPES
                or content_type.endswith("+json")
                or content_type.endswith("+xml")
            )

            if not is_text:
                raise ValueError(
                    "The knowledge source must return a supported text content type."
                )

            text = _read_bounded_response(response)

    except requests.exceptions.Timeout as exc:
        raise ValueError("The knowledge source request timed out.") from exc
    except requests.exceptions.SSLError as exc:
        raise ValueError("The knowledge source TLS connection failed.") from exc
    except requests.exceptions.ConnectionError as exc:
        raise ValueError("The knowledge source could not be reached.") from exc
    except requests.exceptions.RequestException as exc:
        raise ValueError("The knowledge source request failed.") from exc

    if content_type in {"text/html", "application/xhtml+xml"}:
        parser = HTMLTextExtractor()
        parser.feed(text)
        parser.close()
        return parser.get_text()

    return text


def load_source(source: dict) -> dict:
    """Load one configured knowledge source after validating its shape."""
    if not isinstance(source, dict):
        raise ValueError("The knowledge source configuration is invalid.")

    source_type = source.get("type")
    source_id = source.get("id")
    location = source.get("location")
    capabilities = source.get("capabilities", [])

    if source_type not in {"file", "url"}:
        raise ValueError(
            f"Unsupported knowledge source type: {source_type}"
        )

    if not isinstance(source_id, str) or not source_id.strip():
        raise ValueError("The knowledge source ID is invalid.")

    if not isinstance(location, str) or not location.strip():
        raise ValueError("The knowledge source location is invalid.")

    if not isinstance(capabilities, list) or not all(
        isinstance(capability, str) and capability.strip()
        for capability in capabilities
    ):
        raise ValueError("The knowledge source capabilities are invalid.")

    if source_type == "file":
        content = load_file(location)
    else:
        content = load_url(location)

    return {
        "id": source_id,
        "content": content,
        "capabilities": capabilities,
        "source_type": source_type,
        "location": location,
    }


def _safe_source_failure(source, index: int, exc: Exception) -> dict:
    """Build a failure record without exposing source URLs or credentials."""
    if isinstance(source, dict):
        candidate_id = source.get("id")
        candidate_type = source.get("type")
    else:
        candidate_id = None
        candidate_type = None

    source_id = (
        candidate_id.strip()
        if isinstance(candidate_id, str) and candidate_id.strip()
        else f"source-{index + 1}"
    )
    source_type = (
        candidate_type
        if isinstance(candidate_type, str)
        else "unknown"
    )

    # Exceptions raised by load_file/load_url use controlled messages.
    # Unexpected exceptions get a generic public message to avoid leaking URLs.
    safe_error = (
        str(exc)
        if isinstance(exc, (ValueError, FileNotFoundError))
        else "The knowledge source could not be loaded."
    )

    logger.warning(
        "Knowledge source '%s' of type '%s' failed to load (%s).",
        source_id,
        source_type,
        type(exc).__name__,
    )

    return {
        "source_id": source_id,
        "source_type": source_type,
        "status": "failed",
        "error": safe_error,
    }


def load_knowledge_sources_with_errors(
    knowledge_config: dict,
) -> tuple[list[dict], list[dict]]:
    """Load configured sources independently.

    Returns ``(documents, failures)``. An absent or empty source list is a
    valid no-op. If one configured source fails, other sources are still
    attempted. Invalid top-level configuration remains a configuration error.
    """
    if not isinstance(knowledge_config, dict):
        raise ValueError("The knowledge configuration is invalid.")

    sources = knowledge_config.get("sources", [])
    if not isinstance(sources, list):
        raise ValueError("Knowledge sources must be configured as a list.")

    documents = []
    failures = []

    for index, source in enumerate(sources):
        try:
            documents.append(load_source(source))
        except Exception as exc:
            failures.append(_safe_source_failure(source, index, exc))

    return documents, failures


def load_knowledge_sources(knowledge_config: dict) -> list[dict]:
    """Load all configured knowledge sources, failing on any source error.

    Retained for callers that explicitly require all sources to load. The
    ingestion service uses ``load_knowledge_sources_with_errors`` so optional
    document/URL combinations and partial source failures are handled safely.
    """
    if not isinstance(knowledge_config, dict):
        raise ValueError("The knowledge configuration is invalid.")

    sources = knowledge_config.get("sources", [])
    if not isinstance(sources, list):
        raise ValueError("Knowledge sources must be configured as a list.")

    return [load_source(source) for source in sources]
