from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from app.models.enums import ProviderKind, UsageSource


@dataclass(slots=True)
class ProviderRequest:
    model: str
    prompt: str
    system_prompt: str = ""
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None
    timeout_seconds: float = 120.0
    extra_parameters: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ProviderUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cached_input_tokens: int | None = None
    reasoning_tokens: int | None = None
    actual_cost: float | None = None
    currency: str = "USD"
    source: UsageSource = UsageSource.UNAVAILABLE
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def reported(self) -> bool:
        return self.source is UsageSource.PROVIDER_REPORTED


@dataclass(slots=True)
class ProviderResponse:
    content: str
    model: str
    finish_reason: str | None = None
    usage: ProviderUsage = field(default_factory=ProviderUsage)
    provider_request_id: str | None = None
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ProviderChunk:
    text: str = ""
    finish_reason: str | None = None
    usage: ProviderUsage | None = None
    provider_request_id: str | None = None


@dataclass(slots=True)
class ProviderModelInfo:
    model_id: str
    display_name: str = ""
    context_window: int | None = None
    capabilities: dict[str, Any] = field(default_factory=dict)
    input_cost_per_million: float | None = None
    output_cost_per_million: float | None = None


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, code: str = "provider_error", retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class ProviderConnectionError(ProviderError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="provider_unreachable", retryable=True)


class ProviderAuthError(ProviderError):
    def __init__(self, message: str = "Provider rejected the configured credential.") -> None:
        super().__init__(message, code="provider_auth_failed", retryable=False)


class ProviderRateLimitError(ProviderError):
    def __init__(self, message: str = "Provider rate limit reached.") -> None:
        super().__init__(message, code="provider_rate_limited", retryable=True)


class ProviderResponseError(ProviderError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="provider_invalid_response", retryable=False)


class BaseAIProvider(ABC):
    kind: ProviderKind
    default_base_url: str = ""

    def __init__(self, *, base_url: str | None, api_key: str | None, extra_headers: dict[str, str] | None = None) -> None:
        self.base_url = (base_url or self.default_base_url).rstrip("/")
        self.api_key = api_key
        self.extra_headers = extra_headers or {}

    @abstractmethod
    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        """Generate a complete response."""

    @abstractmethod
    async def stream(self, request: ProviderRequest) -> AsyncIterator[ProviderChunk]:
        """Stream response deltas. Implementations must yield a final usage-bearing chunk."""

    @abstractmethod
    async def list_models(self) -> list[ProviderModelInfo]:
        """Return models discoverable from the provider."""

    async def test_connection(self) -> tuple[bool, str, dict[str, Any]]:
        models = await self.list_models()
        return True, f"Connected. {len(models)} model(s) discovered.", {"model_count": len(models)}

    @staticmethod
    def _usage(
        *,
        input_tokens: int | None,
        output_tokens: int | None,
        cached_input_tokens: int | None = None,
        reasoning_tokens: int | None = None,
        actual_cost: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ProviderUsage:
        if input_tokens is None and output_tokens is None:
            source = UsageSource.UNAVAILABLE
            total = None
        else:
            source = UsageSource.PROVIDER_REPORTED
            total = (
                (input_tokens or 0) + (output_tokens or 0)
                if input_tokens is not None and output_tokens is not None
                else None
            )
        return ProviderUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total,
            cached_input_tokens=cached_input_tokens,
            reasoning_tokens=reasoning_tokens,
            actual_cost=actual_cost,
            source=source,
            metadata=metadata or {},
        )
