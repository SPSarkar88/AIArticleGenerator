from __future__ import annotations

from app.ai.providers.base import ProviderModelInfo
from app.ai.providers.ollama_provider import OllamaProvider


def test_provider_crud_never_returns_api_key(client) -> None:  # noqa: ANN001
    created = client.post(
        "/api/providers",
        json={
            "name": "Test OpenAI",
            "kind": "openai",
            "base_url": "https://api.openai.com/v1",
            "api_key": "sk-very-secret-key",
            "enabled": True,
            "notes": "test provider",
        },
    )
    assert created.status_code == 201, created.text
    provider = created.json()
    assert provider["has_api_key"] is True
    assert "api_key" not in provider
    assert "sk-very-secret-key" not in created.text

    listed = client.get("/api/providers")
    assert listed.status_code == 200
    assert "sk-very-secret-key" not in listed.text

    updated = client.put(
        f"/api/providers/{provider['id']}",
        json={"notes": "updated note", "enabled": False},
    )
    assert updated.status_code == 200
    assert updated.json()["notes"] == "updated note"
    assert updated.json()["enabled"] is False
    assert "sk-very-secret-key" not in updated.text

    deleted = client.delete(f"/api/providers/{provider['id']}")
    assert deleted.status_code == 204


def test_provider_name_is_unique(client) -> None:  # noqa: ANN001
    payload = {
        "name": "Duplicate Provider",
        "kind": "openai",
        "base_url": "https://api.openai.com/v1",
    }
    assert client.post("/api/providers", json=payload).status_code == 201
    duplicate = client.post("/api/providers", json=payload)
    assert duplicate.status_code == 409


def test_provider_assigned_to_task_cannot_be_deleted(client) -> None:  # noqa: ANN001
    providers = client.get("/api/providers").json()
    ollama = next(item for item in providers if item["kind"] == "ollama")
    config = client.post(
        "/api/settings/task-models",
        json={
            "task_type": "article_writing",
            "provider_id": ollama["id"],
            "model_identifier": "llama3.2",
            "temperature": 0.4,
            "max_output_tokens": 4000,
        },
    )
    assert config.status_code == 200, config.text
    assert config.json()["task_type"] == "article_writing"
    assert config.json()["provider_name"] == ollama["name"]

    configured = client.get("/api/settings/task-models")
    assert configured.status_code == 200
    assert any(item["task_type"] == "article_writing" for item in configured.json())

    blocked = client.delete(f"/api/providers/{ollama['id']}")
    assert blocked.status_code == 409

    removed = client.delete("/api/settings/task-models/article_writing")
    assert removed.status_code == 204
    assert client.delete(f"/api/providers/{ollama['id']}").status_code == 204


def test_connection_test_uses_provider_adapter(client, monkeypatch) -> None:  # noqa: ANN001
    async def fake_list_models(self):  # noqa: ANN001, ANN202
        return [
            ProviderModelInfo(model_id="llama3.2", display_name="Llama 3.2"),
            ProviderModelInfo(model_id="qwen2.5", display_name="Qwen 2.5"),
        ]

    monkeypatch.setattr(OllamaProvider, "list_models", fake_list_models)
    response = client.post(
        "/api/providers/test",
        json={"kind": "ollama", "base_url": "http://localhost:11434"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is True
    assert body["models_found"] == 2
    assert body["latency_ms"] is not None
    assert body["details"]["provider_kind"] == "ollama"


def test_model_discovery_persists_models(client, monkeypatch) -> None:  # noqa: ANN001
    async def fake_list_models(self):  # noqa: ANN001, ANN202
        return [
            ProviderModelInfo(
                model_id="llama3.2",
                display_name="Llama 3.2",
                context_window=8192,
                capabilities={"chat": True},
            )
        ]

    monkeypatch.setattr(OllamaProvider, "list_models", fake_list_models)
    providers = client.get("/api/providers").json()
    ollama = next(item for item in providers if item["kind"] == "ollama")
    discovered = client.post("/api/models/discover", json={"provider_id": ollama["id"]})
    assert discovered.status_code == 200, discovered.text
    assert discovered.json()[0]["model_id"] == "llama3.2"
    assert discovered.json()[0]["context_window"] == 8192

    models = client.get(f"/api/models?provider_id={ollama['id']}")
    assert models.status_code == 200
    assert len(models.json()) == 1
