from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.ai.providers.base import (
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderModelInfo,
    ProviderRateLimitError,
    ProviderResponseError,
)


def _summarize_error(body: bytes) -> str:
    text = body.decode("utf-8", errors="replace").strip()
    return text[:500] if text else "Provider returned an empty error response."


async def ensure_success(response: httpx.Response) -> None:
    if response.status_code < 400:
        return
    if response.status_code in (401, 403):
        raise ProviderAuthError()
    body = await response.aread()
    if response.status_code == 429:
        raise ProviderRateLimitError(_summarize_error(body))
    raise ProviderError(
        f"Provider returned HTTP {response.status_code}: {_summarize_error(body)}",
        code=f"provider_http_{response.status_code}",
        retryable=response.status_code >= 500,
    )


async def request_json(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    **kwargs: Any,
) -> tuple[dict[str, Any], httpx.Headers]:
    try:
        response = await client.request(method, url, **kwargs)
    except httpx.TimeoutException as exc:
        raise ProviderError("Provider request timed out.", code="provider_timeout", retryable=True) from exc
    except httpx.HTTPError as exc:
        raise ProviderConnectionError(f"Unable to reach provider: {exc}") from exc
    await ensure_success(response)
    try:
        payload = response.json()
    except ValueError as exc:
        raise ProviderResponseError("Provider returned a non-JSON response.") from exc
    if not isinstance(payload, dict):
        raise ProviderResponseError("Provider returned an unexpected JSON shape.")
    return payload, response.headers


async def iter_sse_json(response: httpx.Response) -> AsyncIterator[dict[str, Any]]:
    """Parse server-sent events, ignoring comments and malformed keep-alives."""
    data_lines: list[str] = []
    async for line in response.aiter_lines():
        if not line:
            if data_lines:
                payload = "\n".join(data_lines)
                data_lines.clear()
                if payload.strip() == "[DONE]":
                    yield {"__done__": True}
                    continue
                try:
                    parsed = json.loads(payload)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict):
                    yield parsed
            continue
        if line.startswith(":"):
            continue
        if line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    if data_lines:
        try:
            parsed = json.loads("\n".join(data_lines))
            if isinstance(parsed, dict):
                yield parsed
        except json.JSONDecodeError:
            pass


def model_info_from_openai(item: dict[str, Any]) -> ProviderModelInfo:
    pricing = item.get("pricing") or {}
    prompt_price = pricing.get("prompt")
    completion_price = pricing.get("completion")
    input_cost = None
    output_cost = None
    try:
        if prompt_price is not None:
            input_cost = float(prompt_price) * 1_000_000
        if completion_price is not None:
            output_cost = float(completion_price) * 1_000_000
    except (TypeError, ValueError):
        pass
    context = item.get("context_length") or item.get("context_window")
    return ProviderModelInfo(
        model_id=str(item.get("id", "")),
        display_name=str(item.get("name") or item.get("id", "")),
        context_window=int(context) if isinstance(context, (int, float)) else None,
        capabilities={},
        input_cost_per_million=input_cost,
        output_cost_per_million=output_cost,
    )
