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


class AnthropicProvider(BaseAIProvider):
    kind = ProviderKind.ANTHROPIC
    default_base_url = "https://api.anthropic.com"
    api_version = "2023-06-01"

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise ProviderError(
                "No Anthropic API key is configured.", code="provider_missing_credential"
            )
        return {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": self.api_version,
            **self.extra_headers,
        }

    def _payload(self, request: ProviderRequest, *, stream: bool) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_tokens or 4096,
            "messages": [{"role": "user", "content": request.prompt}],
            "stream": stream,
        }
        if request.system_prompt:
            payload["system"] = request.system_prompt
        if request.temperature is not None:
            payload["temperature"] = request.temperature
        if request.top_p is not None:
            payload["top_p"] = request.top_p
        payload.update(request.extra_parameters)
        return payload

    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        timeout = httpx.Timeout(request.timeout_seconds, connect=15.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            payload, headers = await request_json(
                client,
                "POST",
                f"{self.base_url}/v1/messages",
                headers=self._headers(),
                json=self._payload(request, stream=False),
            )
        blocks = payload.get("content") or []
        content = "".join(
            block.get("text", "") for block in blocks if block.get("type") == "text"
        )
        if not content and payload.get("stop_reason") not in {"max_tokens", "end_turn", "stop_sequence"}:
            raise ProviderResponseError("Anthropic returned no text content.")
        usage_payload = payload.get("usage") or {}
        usage = self._usage(
            input_tokens=usage_payload.get("input_tokens"),
            output_tokens=usage_payload.get("output_tokens"),
            cached_input_tokens=usage_payload.get("cache_read_input_tokens"),
            metadata={"provider_usage": usage_payload},
        )
        return ProviderResponse(
            content=content,
            model=str(payload.get("model") or request.model),
            finish_reason=payload.get("stop_reason"),
            usage=usage,
            provider_request_id=payload.get("id") or headers.get("request-id"),
            raw_metadata={"type": payload.get("type")},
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
                    f"{self.base_url}/v1/messages",
                    headers=self._headers(),
                    json=self._payload(request, stream=True),
                ) as response:
                    await ensure_success(response)
                    request_id = response.headers.get("request-id")
                    async for event in iter_sse_json(response):
                        event_type = event.get("type")
                        if event_type == "message_start":
                            message = event.get("message") or {}
                            model = str(message.get("model") or model)
                            request_id = request_id or message.get("id")
                            start_usage = message.get("usage") or {}
                            usage = self._usage(
                                input_tokens=start_usage.get("input_tokens"),
                                output_tokens=start_usage.get("output_tokens"),
                                cached_input_tokens=start_usage.get("cache_read_input_tokens"),
                            )
                        elif event_type == "content_block_delta":
                            delta = event.get("delta") or {}
                            if delta.get("type") == "text_delta" and delta.get("text"):
                                yield ProviderChunk(text=delta["text"])
                        elif event_type == "message_delta":
                            delta = event.get("delta") or {}
                            finish_reason = delta.get("stop_reason") or finish_reason
                            delta_usage = event.get("usage") or {}
                            if delta_usage:
                                usage = self._usage(
                                    input_tokens=usage.input_tokens,
                                    output_tokens=delta_usage.get("output_tokens", usage.output_tokens),
                                    cached_input_tokens=usage.cached_input_tokens,
                                    metadata={"provider_usage": delta_usage},
                                )
                        elif event_type == "error":
                            error = event.get("error") or {}
                            raise ProviderError(
                                f"Anthropic stream error: {error.get('message', 'unknown error')}",
                                code="provider_stream_error",
                                retryable=error.get("type") in {"overloaded_error", "api_error"},
                            )
            except httpx.TimeoutException as exc:
                raise ProviderError(
                    "Anthropic stream timed out.", code="provider_timeout", retryable=True
                ) from exc
            except httpx.HTTPError as exc:
                raise ProviderError(
                    f"Anthropic stream failed: {exc}", code="provider_unreachable", retryable=True
                ) from exc
        yield ProviderChunk(text="", finish_reason=finish_reason, usage=usage, provider_request_id=request_id)

    async def list_models(self) -> list[ProviderModelInfo]:
        timeout = httpx.Timeout(30.0, connect=10.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            payload, _ = await request_json(
                client, "GET", f"{self.base_url}/v1/models", headers=self._headers()
            )
        items = payload.get("data") or []
        return [
            ProviderModelInfo(
                model_id=str(item.get("id", "")),
                display_name=str(item.get("display_name") or item.get("id", "")),
                capabilities={"type": item.get("type")},
            )
            for item in items
            if item.get("id")
        ]
