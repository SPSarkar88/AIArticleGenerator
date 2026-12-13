from __future__ import annotations

import json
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
from app.ai.providers.http_utils import ensure_success, request_json
from app.models.enums import ProviderKind, UsageSource


class OllamaProvider(BaseAIProvider):
    kind = ProviderKind.OLLAMA
    default_base_url = "http://localhost:11434"

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _payload(self, request: ProviderRequest, *, stream: bool) -> dict[str, Any]:
        extra = dict(request.extra_parameters)
        options: dict[str, Any] = {}
        if request.temperature is not None:
            options["temperature"] = request.temperature
        if request.top_p is not None:
            options["top_p"] = request.top_p
        if request.max_tokens is not None:
            options["num_predict"] = request.max_tokens
        options.update(extra.pop("options", {}))
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})
        return {
            "model": request.model,
            "messages": messages,
            "stream": stream,
            "options": options,
            **extra,
        }

    @staticmethod
    def _usage_from_payload(payload: dict[str, Any]) -> ProviderUsage:
        prompt_count = payload.get("prompt_eval_count")
        eval_count = payload.get("eval_count")
        if prompt_count is None and eval_count is None:
            return ProviderUsage()
        return ProviderUsage(
            input_tokens=prompt_count,
            output_tokens=eval_count,
            total_tokens=(
                int(prompt_count or 0) + int(eval_count or 0)
                if prompt_count is not None and eval_count is not None
                else None
            ),
            source=UsageSource.PROVIDER_REPORTED,
            metadata={
                "prompt_eval_duration": payload.get("prompt_eval_duration"),
                "eval_duration": payload.get("eval_duration"),
                "load_duration": payload.get("load_duration"),
            },
        )

    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        timeout = httpx.Timeout(request.timeout_seconds, connect=10.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            payload, headers = await request_json(
                client,
                "POST",
                f"{self.base_url}/api/chat",
                headers=self._headers(),
                json=self._payload(request, stream=False),
            )
        message = payload.get("message") or {}
        content = message.get("content") or ""
        if not content and not payload.get("done"):
            raise ProviderResponseError("Ollama returned no message content.")
        return ProviderResponse(
            content=content,
            model=str(payload.get("model") or request.model),
            finish_reason=payload.get("done_reason"),
            usage=self._usage_from_payload(payload),
            provider_request_id=headers.get("x-request-id"),
            raw_metadata={"done": payload.get("done")},
        )

    async def stream(self, request: ProviderRequest) -> AsyncIterator[ProviderChunk]:
        timeout = httpx.Timeout(request.timeout_seconds, connect=10.0)
        final_usage = ProviderUsage()
        finish_reason: str | None = None
        async with httpx.AsyncClient(timeout=timeout) as client:
            try:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/api/chat",
                    headers=self._headers(),
                    json=self._payload(request, stream=True),
                ) as response:
                    await ensure_success(response)
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            payload = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        message = payload.get("message") or {}
                        text = message.get("content") or ""
                        if text:
                            yield ProviderChunk(text=text)
                        if payload.get("done"):
                            finish_reason = payload.get("done_reason")
                            final_usage = self._usage_from_payload(payload)
                            break
            except httpx.TimeoutException as exc:
                raise ProviderError(
                    "Ollama stream timed out.", code="provider_timeout", retryable=True
                ) from exc
            except httpx.HTTPError as exc:
                raise ProviderError(
                    f"Ollama stream failed: {exc}", code="provider_unreachable", retryable=True
                ) from exc
        yield ProviderChunk(finish_reason=finish_reason, usage=final_usage)

    async def list_models(self) -> list[ProviderModelInfo]:
        timeout = httpx.Timeout(20.0, connect=5.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            payload, _ = await request_json(
                client, "GET", f"{self.base_url}/api/tags", headers=self._headers()
            )
        items = payload.get("models") or []
        return [
            ProviderModelInfo(
                model_id=str(item.get("name") or item.get("model") or ""),
                display_name=str(item.get("name") or item.get("model") or ""),
                capabilities={
                    "local": True,
                    "size": item.get("size"),
                    "family": (item.get("details") or {}).get("family"),
                },
            )
            for item in items
            if item.get("name") or item.get("model")
        ]

    async def test_connection(self) -> tuple[bool, str, dict[str, Any]]:
        models = await self.list_models()
        return True, f"Connected to Ollama. {len(models)} local model(s) found.", {
            "model_count": len(models),
            "local": True,
        }
