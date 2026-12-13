from __future__ import annotations

from app.ai.providers.google_provider import GoogleProvider


async def test_google_list_models_keeps_gemini_identifiers(monkeypatch) -> None:  # noqa: ANN001
    async def fake_request_json(client, method, url, **kwargs):  # noqa: ANN001, ANN202
        return (
            {
                "models": [
                    {
                        "name": "models/gemini-2.0-flash",
                        "displayName": "Gemini 2.0 Flash",
                        "inputTokenLimit": 1048576,
                        "supportedGenerationMethods": ["generateContent", "countTokens"],
                    },
                    {
                        "name": "models/gemini-1.5-pro",
                        "displayName": "Gemini 1.5 Pro",
                        "inputTokenLimit": 2097152,
                        # Some responses omit the method list; keep the model.
                    },
                    {
                        "name": "models/text-embedding-004",
                        "displayName": "Text Embedding 004",
                        "supportedGenerationMethods": ["embedContent"],
                    },
                ]
            },
            {},
        )

    monkeypatch.setattr(
        "app.ai.providers.google_provider.request_json", fake_request_json
    )
    provider = GoogleProvider(
        base_url="https://generativelanguage.googleapis.com", api_key="test-key"
    )
    models = await provider.list_models()

    ids = [model.model_id for model in models]
    assert "gemini-2.0-flash" in ids
    assert "gemini-1.5-pro" in ids
    # Embedding-only models are not usable for writing tasks.
    assert "text-embedding-004" not in ids
    flash = next(model for model in models if model.model_id == "gemini-2.0-flash")
    assert flash.display_name == "Gemini 2.0 Flash"
    assert flash.context_window == 1048576


async def test_google_list_models_requires_api_key() -> None:
    provider = GoogleProvider(
        base_url="https://generativelanguage.googleapis.com", api_key=None
    )
    try:
        await provider.list_models()
    except Exception as exc:  # noqa: BLE001
        assert "API key" in str(exc)
    else:  # pragma: no cover - defensive
        raise AssertionError("Expected a missing credential error.")
