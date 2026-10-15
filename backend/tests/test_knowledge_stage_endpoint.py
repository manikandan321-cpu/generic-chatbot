from fastapi.testclient import TestClient

from app import main


client = TestClient(main.app)


def valid_payload():
    return {
        "sources": [
            {
                "id": "manual",
                "type": "file",
                "location": "knowledge/guide.md",
                "capabilities": ["application_information"],
            }
        ]
    }


def test_stage_endpoint_rejects_missing_key(monkeypatch):
    monkeypatch.setenv(
        "ORCHESTRATE_INTERNAL_API_KEY",
        "test-internal-secret",
    )

    response = client.post(
        "/api/internal/knowledge/stage",
        json=valid_payload(),
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid internal API credentials."
    )


def test_stage_endpoint_rejects_incorrect_key(monkeypatch):
    monkeypatch.setenv(
        "ORCHESTRATE_INTERNAL_API_KEY",
        "test-internal-secret",
    )

    response = client.post(
        "/api/internal/knowledge/stage",
        json=valid_payload(),
        headers={"X-Internal-API-Key": "incorrect-secret"},
    )

    assert response.status_code == 401


def test_stage_endpoint_requires_configured_secret(monkeypatch):
    monkeypatch.delenv(
        "ORCHESTRATE_INTERNAL_API_KEY",
        raising=False,
    )

    response = client.post(
        "/api/internal/knowledge/stage",
        json=valid_payload(),
        headers={"X-Internal-API-Key": "any-secret"},
    )

    assert response.status_code == 503


def test_authenticated_request_stages_configured_sources(monkeypatch):
    monkeypatch.setenv(
        "ORCHESTRATE_INTERNAL_API_KEY",
        "test-internal-secret",
    )

    captured = {}

    def fake_stage(knowledge_config):
        captured.update(knowledge_config)
        return {
            "knowledge_set_id": "test-set-123",
            "status": "staged",
            "empty": False,
            "source_count": 1,
            "document_count": 1,
            "chunk_count": 3,
        }

    monkeypatch.setattr(main, "stage_knowledge_set", fake_stage)

    response = client.post(
        "/api/internal/knowledge/stage",
        json=valid_payload(),
        headers={
            "X-Internal-API-Key": "test-internal-secret",
        },
    )

    assert response.status_code == 200
    assert response.json()["knowledge_set_id"] == "test-set-123"
    assert response.json()["status"] == "staged"
    assert captured["sources"][0]["id"] == "manual"
    assert captured["sources"][0]["location"] == "knowledge/guide.md"


def test_authenticated_request_accepts_empty_knowledge(monkeypatch):
    monkeypatch.setenv(
        "ORCHESTRATE_INTERNAL_API_KEY",
        "test-internal-secret",
    )

    monkeypatch.setattr(
        main,
        "stage_knowledge_set",
        lambda config: {
            "knowledge_set_id": "empty-test-set",
            "status": "staged",
            "empty": True,
            "source_count": 0,
            "document_count": 0,
            "chunk_count": 0,
        },
    )

    response = client.post(
        "/api/internal/knowledge/stage",
        json={"sources": []},
        headers={
            "X-Internal-API-Key": "test-internal-secret",
        },
    )

    assert response.status_code == 200
    assert response.json()["empty"] is True


def test_stage_endpoint_rejects_invalid_source_type(monkeypatch):
    monkeypatch.setenv(
        "ORCHESTRATE_INTERNAL_API_KEY",
        "test-internal-secret",
    )

    payload = {
        "sources": [
            {
                "id": "manual",
                "type": "unsupported",
                "location": "knowledge/guide.md",
            }
        ]
    }

    response = client.post(
        "/api/internal/knowledge/stage",
        json=payload,
        headers={
            "X-Internal-API-Key": "test-internal-secret",
        },
    )

    assert response.status_code == 422