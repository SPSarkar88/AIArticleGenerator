from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers.base import ProviderUsage
from app.models.ai import AIModel
from app.models.enums import ProviderKind

PRICING_VERSION = "catalog-2026-12-08"

# USD per one million tokens. These are snapshots used for local estimates only.
# Provider-reported cost always takes precedence when available.
PRICING_CATALOG: tuple[tuple[ProviderKind, str, float, float], ...] = (
    (ProviderKind.OPENAI, "gpt-4.1", 2.00, 8.00),
    (ProviderKind.OPENAI, "gpt-4.1-mini", 0.40, 1.60),
    (ProviderKind.OPENAI, "gpt-4.1-nano", 0.10, 0.40),
    (ProviderKind.OPENAI, "gpt-4o-mini", 0.15, 0.60),
    (ProviderKind.OPENAI, "gpt-4o", 2.50, 10.00),
    (ProviderKind.OPENAI, "o3", 2.00, 8.00),
    (ProviderKind.OPENAI, "o4-mini", 1.10, 4.40),
    (ProviderKind.ANTHROPIC, "claude-opus-4", 15.00, 75.00),
    (ProviderKind.ANTHROPIC, "claude-sonnet-4", 3.00, 15.00),
    (ProviderKind.ANTHROPIC, "claude-3-7-sonnet", 3.00, 15.00),
    (ProviderKind.ANTHROPIC, "claude-3-5-haiku", 0.80, 4.00),
    (ProviderKind.GOOGLE, "gemini-2.5-pro", 1.25, 10.00),
    (ProviderKind.GOOGLE, "gemini-2.5-flash", 0.30, 2.50),
    (ProviderKind.GOOGLE, "gemini-2.0-flash", 0.10, 0.40),
)


@dataclass(slots=True)
class CostEstimate:
    input_cost: float | None
    output_cost: float | None
    pricing_snapshot: dict[str, Any] | None
    pricing_version: str | None


def _match_catalog(provider_kind: ProviderKind, model: str) -> tuple[float, float] | None:
    normalized = model.lower()
    for kind, prefix, input_price, output_price in PRICING_CATALOG:
        if kind == provider_kind and normalized.startswith(prefix.lower()):
            return input_price, output_price
    return None


def estimate_cost(
    db: Session,
    *,
    provider_id: int | None,
    provider_kind: ProviderKind,
    model: str,
    usage: ProviderUsage,
) -> CostEstimate:
    input_tokens = usage.input_tokens
    output_tokens = usage.output_tokens

    if provider_kind is ProviderKind.OLLAMA:
        return CostEstimate(
            input_cost=0.0,
            output_cost=0.0,
            pricing_snapshot={"local_provider": True, "provider_charge": 0.0},
            pricing_version="local-zero-cost",
        )

    rates: tuple[float, float] | None = None
    snapshot: dict[str, Any] | None = None
    if provider_id is not None:
        model_record = db.scalar(
            select(AIModel).where(
                AIModel.provider_id == provider_id,
                AIModel.model_id == model,
            )
        )
        if (
            model_record is not None
            and model_record.input_cost_per_million is not None
            and model_record.output_cost_per_million is not None
        ):
            rates = (
                float(model_record.input_cost_per_million),
                float(model_record.output_cost_per_million),
            )
            snapshot = {
                "source": "model_record",
                "input_cost_per_million": rates[0],
                "output_cost_per_million": rates[1],
                "model_id": model,
            }
    if rates is None:
        rates = _match_catalog(provider_kind, model)
        if rates is not None:
            snapshot = {
                "source": "catalog",
                "input_cost_per_million": rates[0],
                "output_cost_per_million": rates[1],
                "model_id": model,
                "effective_date": date(2026, 12, 8).isoformat(),
            }
    if rates is None:
        return CostEstimate(None, None, None, None)

    input_cost = (
        round(input_tokens / 1_000_000 * rates[0], 8) if input_tokens is not None else None
    )
    output_cost = (
        round(output_tokens / 1_000_000 * rates[1], 8) if output_tokens is not None else None
    )
    return CostEstimate(input_cost, output_cost, snapshot, PRICING_VERSION)
