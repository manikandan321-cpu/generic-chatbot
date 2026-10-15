
from pathlib import Path

import pytest

from app.knowledge import upload_service


def test_text_upload_uses_server_generated_filename(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        upload_service,
        "_get_project_root",
        lambda: tmp_path,
    )

    result = upload_service.save_uploaded_knowledge_file(
        r"..\private\company-guide.txt",
        b"Valid UTF-8 knowledge content.",
    )

    assert result["type"] == "file"
    assert result["name"] == "company-guide.txt"
    assert result["location"].startswith("knowledge/uploads/")
    assert ".." not in result["location"]

    stored_path = tmp_path / result["location"]

    assert stored_path.is_file()
    assert stored_path.read_bytes() == b"Valid UTF-8 knowledge content."
    assert stored_path.name != "company-guide.txt"


def test_upload_rejects_legacy_doc(tmp_path, monkeypatch):
    monkeypatch.setattr(
        upload_service,
        "_get_project_root",
        lambda: tmp_path,
    )

    with pytest.raises(ValueError, match="PDF, TXT, MD or DOCX"):
        upload_service.save_uploaded_knowledge_file(
            "legacy.doc",
            b"Old Word document",
        )

    assert not (tmp_path / "knowledge" / "uploads").exists()


def test_upload_rejects_oversized_document(tmp_path, monkeypatch):
    monkeypatch.setattr(
        upload_service,
        "_get_project_root",
        lambda: tmp_path,
    )

    content = b"x" * (upload_service.MAX_KNOWLEDGE_BYTES + 1)

    with pytest.raises(ValueError, match="too large"):
        upload_service.save_uploaded_knowledge_file(
            "guide.txt",
            content,
        )

    assert not (tmp_path / "knowledge" / "uploads").exists()


def test_upload_rejects_invalid_utf8(tmp_path, monkeypatch):
    monkeypatch.setattr(
        upload_service,
        "_get_project_root",
        lambda: tmp_path,
    )

    with pytest.raises(ValueError, match="UTF-8"):
        upload_service.save_uploaded_knowledge_file(
            "guide.txt",
            b"\xff\xfe\xfa",
        )

    assert not (tmp_path / "knowledge" / "uploads").exists()


def test_upload_rejects_empty_document(tmp_path, monkeypatch):
    monkeypatch.setattr(
        upload_service,
        "_get_project_root",
        lambda: tmp_path,
    )

    with pytest.raises(ValueError, match="empty"):
        upload_service.save_uploaded_knowledge_file(
            "guide.md",
            b"",
        )

    assert not (tmp_path / "knowledge" / "uploads").exists()