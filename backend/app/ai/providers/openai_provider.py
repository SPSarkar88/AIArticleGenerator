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
from app.ai.providers.http_utils import (
    ensure_success,
    iter_sse_json,
    model_info_from_openai,
    request_json,
)
from app.models.enums import ProviderKind


class OpenAICompatibleProvider(BaseAIProvider):
    kind = ProviderKind.OPENAI
    default_base_url = "https://api.openai.com/v1"

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if not self.api_key:
            raise ProviderError(
                "No API key is configured for this provider.", code="provider_missing_credential"
            )
        headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _payload(self, request: ProviderRequest, *, stream: bool) -> dict[str, Any]:
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})
        payload: dict[str, Any] = {
            "model": request.model,
            "messages": messages,
            "stream": stream,
        }
        if request.temperature is not None:
            payload["temperature"] = request.temperature
        if request.top_p is not None:
            payload["top_p"] = request.top_p
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens
        if stream:
            payload["stream_options"] = {"include_usage": True}
        payload.update(request.extra_parameters)
        return payload

    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        timeout = httpx.Timeout(request.timeout_seconds, connect=15.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            payload, headers = await request_json(
                client,
                "POST",
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=self._payload(request, stream=False),
            )
        try:
            choice = payload["choices"][0]
            content = choice.get("message", {}).get("content") or ""
            finish_reason = choice.get("finish_reason")
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderResponseError("Provider response did not contain a completion choice.") from exc
        usage_payload = payload.get("usage") or {}
        usage = self._usage(
            input_tokens=usage_payload.get("prompt_tokens"),
            output_tokens=usage_payload.get("completion_tokens"),
            cached_input_tokens=(usage_payload.get("prompt_tokens_details") or {}).get("cached_tokens"),
            reasoning_tokens=(usage_payload.get("completion_tokens_details") or {}).get(
                "reasoning_tokens"
            ),
            actual_cost=usage_payload.get("cost"),
            metadata={"provider_usage": usage_payload},
        )
        return ProviderResponse(
            content=content,
            model=str(payload.get("model") or request.model),
            finish_reason=finish_reason,
            usage=usage,
            provider_request_id=headers.get("x-request-id") or payload.get("id"),
            raw_metadata={"system_fingerprint": payload.get("system_fingerprint")},
        )

    async def stream(self, request: ProviderRequest) -> AsyncIterator[ProviderChunk]:
        timeout = httpx.Timeout(request.timeout_seconds, connect=15.0)
        final_usage = ProviderUsage()
        finish_reason: str | None = None
        provider_request_id: str | None = None
        async with httpx.AsyncClient(timeout=timeout) as client:
            try:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=self._payload(request, stream=True),
                ) as response:
                    await ensure_success(response)
                    provider_request_id = response.headers.get("x-request-id")
                    async for event in iter_sse_json(response):
                        if event.get("__done__"):
                            continue
                        provider_request_id = provider_request_id or event.get("id")
                        choices = event.get("choices") or []
                        if choices:
                            choice = choices[0]
                            delta = choice.get("delta") or {}
                            text = delta.get("content") or ""
                            finish_reason = choice.get("finish_reason") or finish_reason
                            if text:
                                yield ProviderChunk(text=text)
                        if event.get("usage"):
                            usage_payload = event["usage"]
                            final_usage = self._usage(
                                input_tokens=usage_payload.get("prompt_tokens"),
                                output_tokens=usage_payload.get("completion_tokens"),
                                cached_input_tokens=(
                                    usage_payload.get("prompt_tokens_details") or {}
                                ).get("cached_tokens"),
                                reasoning_tokens=(
                                    usage_payload.get("completion_tokens_details") or {}
                                ).get("reasoning_tokens"),
                                actual_cost=usage_payload.get("cost"),
                                metadata={"provider_usage": usage_payload},
                            )
            except httpx.TimeoutException as exc:
                raise ProviderError(
                    "Provider stream timed out.", code="provider_timeout", retryable=True
                ) from exc
            except httpx.HTTPError as exc:
                raise ProviderError(
                    f"Provider stream failed: {exc}", code="provider_unreachable", retryable=True
                ) from exc
        yield ProviderChunk(
            finish_reason=finish_reason,
            usage=final_usage,
            provider_request_id=provider_request_id,
        )

    async def list_models(self) -> list[ProviderModelInfo]:
        timeout = httpx.Timeout(30.0, connect=10.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            payload, _ = await request_json(
                client, "GET", f"{self.base_url}/models", headers=self._headers()
            )
        data = payload.get("data") or []
        return [model_info_from_openai(item) for item in data if item.get("id")]


class OpenRouterProvider(OpenAICompatibleProvider):
    kind = ProviderKind.OPENROUTER
    default_base_url = "https://openrouter.ai/api/v1"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.extra_headers.setdefault("HTTP-Referer", "http://localhost:5173")
        self.extra_headers.setdefault("X-Title", "AI Editorial Workspace")
