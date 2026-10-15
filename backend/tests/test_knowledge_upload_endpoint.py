
from fastapi.testclient import TestClient

from app import main


client = TestClient(main.app)


def test_upload_endpoint_rejects_missing_credentials(monkeypatch):
    monkeypatch.setenv(
        "ORCHESTRATE_INTERNAL_API_KEY",
        "test-internal-secret",
    )

    response = client.post(
        "/api/internal/knowledge/upload",
        files={"file": ("guide.txt", b"Hello knowledge", "text/plain")},
    )

    assert response.status_code == 401


def test_upload_endpoint_rejects_wrong_credentials(monkeypatch):
    monkeypatch.setenv(
        "ORCHESTRATE_INTERNAL_API_KEY",
        "test-internal-secret",
    )

    response = client.post(
        "/api/internal/knowledge/upload",
        files={"file": ("guide.txt", b"Hello knowledge", "text/plain")},
        headers={"X-Internal-API-Key": "wrong-key"},
    )

    assert response.status_code == 401


def test_upload_endpoint_accepts_valid_upload(monkeypatch):
    monkeypatch.setenv(
        "ORCHESTRATE_INTERNAL_API_KEY",
        "test-internal-secret",
    )

    captured = {}

    def fake_save(filename, content):
        captured["filename"] = filename
        captured["content"] = content
        return {
            "id": "generated-id",
            "type": "file",
            "name": filename,
            "location": "knowledge/uploads/generated-id.txt",
            "size": len(content),
            "status": "Uploaded",
        }

    monkeypatch.setattr(
        main,
        "save_uploaded_knowledge_file",
        fake_save,
    )

    response = client.post(
        "/api/internal/knowledge/upload",
        files={
            "file": (
                "guide.txt",
                b"Hello knowledge",
                "text/plain",
            )
        },
        headers={
            "X-Internal-API-Key": "test-internal-secret",
        },
    )

    assert response.status_code == 200
    assert response.json()["id"] == "generated-id"
    assert captured["filename"] == "guide.txt"
    assert captured["content"] == b"Hello knowledge"


def test_upload_endpoint_rejects_oversized_content(monkeypatch):
    monkeypatch.setenv(
        "ORCHESTRATE_INTERNAL_API_KEY",
        "test-internal-secret",
    )

    def unexpected_save(**kwargs):
        raise AssertionError("Oversized content must not be saved.")

    monkeypatch.setattr(
        main,
        "save_uploaded_knowledge_file",
        unexpected_save,
    )

    from app.knowledge.loader import MAX_KNOWLEDGE_BYTES

    response = client.post(
        "/api/internal/knowledge/upload",
        files={
            "file": (
                "large.txt",
                b"x" * (MAX_KNOWLEDGE_BYTES + 1),
                "text/plain",
            )
        },
        headers={
            "X-Internal-API-Key": "test-internal-secret",
        },
    )

    assert response.status_code == 413