from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.ai.providers.base import (
    BaseAIProvider,
    ProviderChunk,
    ProviderError,
    ProviderModelInfo,
    ProviderRequest,
    ProviderResponse,
    ProviderResponseError,
    ProviderUsage,
)
from app.ai.providers.http_utils import ensure_success, iter_sse_json, request_json
from app.models.enums import ProviderKind


class GoogleProvider(BaseAIProvider):
    kind = ProviderKind.GOOGLE
    default_base_url = "https://generativelanguage.googleapis.com"

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise ProviderError(
                "No Google AI API key is configured.", code="provider_missing_credential"
            )
        return {"Content-Type": "application/json", "x-goog-api-key": self.api_key, **self.extra_headers}

    @staticmethod
    def _model_path(model: str) -> str:
        return model if model.startswith("models/") else f"models/{model}"

    def _payload(self, request: ProviderRequest) -> dict[str, Any]:
        extra = dict(request.extra_parameters)
        generation_config: dict[str, Any] = {}
        if request.temperature is not None:
            generation_config["temperature"] = request.temperature
        if request.top_p is not None:
            generation_config["topP"] = request.top_p
        if request.max_tokens is not None:
            generation_config["maxOutputTokens"] = request.max_tokens
        generation_config.update(extra.pop("generationConfig", {}))
        payload: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": request.prompt}]}],
            "generationConfig": generation_config,
            **extra,
        }
        if request.system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": request.system_prompt}]}
        return payload

    @staticmethod
    def _extract_text(payload: dict[str, Any]) -> tuple[str, str | None]:
        candidates = payload.get("candidates") or []
        if not candidates:
            block_reason = (payload.get("promptFeedback") or {}).get("blockReason")
            if block_reason:
                return "", f"blocked:{block_reason}"
            raise ProviderResponseError("Google returned no candidates.")
        candidate = candidates[0]
        parts = (candidate.get("content") or {}).get("parts") or []
        # Thought summaries are not article text. Filter them out even when the
        # provider returns them alongside the visible answer.
        text = "".join(
            part.get("text", "")
            for part in parts
            if isinstance(part, dict) and not part.get("thought")
        )
        return text, candidate.get("finishReason")

    def _usage_from_payload(self, usage_payload: dict[str, Any]) -> ProviderUsage:
        return self._usage(
            input_tokens=usage_payload.get("promptTokenCount"),
            output_tokens=usage_payload.get("candidatesTokenCount"),
            cached_input_tokens=usage_payload.get("cachedContentTokenCount"),
            reasoning_tokens=usage_payload.get("thoughtsTokenCount"),
            metadata={"provider_usage": usage_payload},
        )

    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        timeout = httpx.Timeout(request.timeout_seconds, connect=15.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            payload, headers = await request_json(
                client,
                "POST",
                f"{self.base_url}/v1beta/{self._model_path(request.model)}:generateContent",
                headers=self._headers(),
                json=self._payload(request),
            )
        content, finish_reason = self._extract_text(payload)
        usage = self._usage_from_payload(payload.get("usageMetadata") or {})
        return ProviderResponse(
            content=content,
            model=str(payload.get("modelVersion") or request.model),
            finish_reason=finish_reason,
            usage=usage,
            provider_request_id=headers.get("x-goog-request-id"),
            raw_metadata={"prompt_feedback": payload.get("promptFeedback")},
        )

    async def stream(self, request: ProviderRequest) -> AsyncIterator[ProviderChunk]:
        timeout = httpx.Timeout(request.timeout_seconds, connect=15.0)
        usage = ProviderUsage()
        finish_reason: str | None = None
        request_id: str | None = None
        model = request.model
        async with httpx.AsyncClient(timeout=timeout) as client:
            try:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/v1beta/{self._model_path(request.model)}:streamGenerateContent?alt=sse",
                    headers=self._headers(),
                    json=self._payload(request),
                ) as response:
                    await ensure_success(response)
                    request_id = response.headers.get("x-goog-request-id")
                    async for event in iter_sse_json(response):
                        content, event_finish = self._extract_text(event)
                        model = str(event.get("modelVersion") or model)
                        finish_reason = event_finish or finish_reason
                        if content:
                            yield ProviderChunk(text=content)
                        if event.get("usageMetadata"):
                            usage = self._usage_from_payload(event["usageMetadata"])
            except httpx.TimeoutException as exc:
                raise ProviderError(
                    "Google stream timed out.", code="provider_timeout", retryable=True
                ) from exc
            except httpx.HTTPError as exc:
                raise ProviderError(
                    f"Google stream failed: {exc}", code="provider_unreachable", retryable=True
                ) from exc
        yield ProviderChunk(finish_reason=finish_reason, usage=usage, provider_request_id=request_id)

    async def list_models(self) -> list[ProviderModelInfo]:
        timeout = httpx.Timeout(30.0, connect=10.0)
        models: list[ProviderModelInfo] = []
        seen: set[str] = set()
        async with httpx.AsyncClient(timeout=timeout) as client:
            page_token: str | None = None
            for _ in range(10):
                params: dict[str, Any] = {"pageSize": 1000}
                if page_token:
                    params["pageToken"] = page_token
                payload, _ = await request_json(
                    client,
                    "GET",
                    f"{self.base_url}/v1beta/models",
                    headers=self._headers(),
                    params=params,
                )
                for item in payload.get("models") or []:
                    methods = item.get("supportedGenerationMethods") or []
                    # Embedding-only models are not useful for this workspace. When
                    # the API omits the method list we still keep the model so that
                    # valid Gemini identifiers are never hidden from the model list.
                    if methods and not any(
                        method in {"generateContent", "streamGenerateContent"}
                        for method in methods
                    ):
                        continue
                    model_id = str(item.get("name", "")).removeprefix("models/")
                    if not model_id or model_id in seen:
                        continue
                    seen.add(model_id)
                    models.append(
                        ProviderModelInfo(
                            model_id=model_id,
                            display_name=str(item.get("displayName") or model_id),
                            context_window=item.get("inputTokenLimit"),
                            capabilities={"methods": methods},
                        )
                    )
                page_token = payload.get("nextPageToken")
                if not page_token:
                    break
        return models
