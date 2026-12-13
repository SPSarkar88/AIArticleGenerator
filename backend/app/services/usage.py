from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.pricing import estimate_cost
from app.ai.providers.base import ProviderUsage
from app.core.config import get_settings
from app.models.ai import GenerationExecution, TokenUsage
from app.models.enums import ExecutionStatus, ProviderKind, UsageSource
from app.schemas.usage import ArticleUsage, UsageBucket, UsageSummary, UsageTotals


def _sum_optional(values: list[int | None]) -> int | None:
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def _sum_float(values: list[float | None]) -> float | None:
    known = [value for value in values if value is not None]
    return round(sum(known), 8) if known else None


def _bucket_from(rows: list[GenerationExecution], key: str) -> UsageBucket:
    usages = [row.usage for row in rows if row.usage is not None]
    estimated = [
        (usage.estimated_input_cost or 0) + (usage.estimated_output_cost or 0)
        for usage in usages
        if usage.estimated_input_cost is not None or usage.estimated_output_cost is not None
    ]
    return UsageBucket(
        key=key,
        executions=len(rows),
        failed_executions=sum(1 for row in rows if row.status == ExecutionStatus.FAILED),
        input_tokens=_sum_optional([u.input_tokens for u in usages]),
        output_tokens=_sum_optional([u.output_tokens for u in usages]),
        total_tokens=_sum_optional([u.total_tokens for u in usages]),
        cached_input_tokens=_sum_optional([u.cached_input_tokens for u in usages]),
        reasoning_tokens=_sum_optional([u.reasoning_tokens for u in usages]),
        estimated_cost=round(sum(estimated), 8) if estimated else None,
        actual_cost=_sum_float([u.actual_cost for u in usages]),
        reported_executions=sum(1 for u in usages if u.usage_source == UsageSource.PROVIDER_REPORTED),
        estimated_executions=sum(1 for u in usages if u.usage_source == UsageSource.LOCALLY_ESTIMATED),
        unavailable_executions=sum(1 for u in usages if u.usage_source == UsageSource.UNAVAILABLE),
    )


def _totals(rows: list[GenerationExecution]) -> UsageTotals:
    bucket = _bucket_from(rows, "total")
    return UsageTotals(
        executions=bucket.executions,
        failed_executions=bucket.failed_executions,
        retried_executions=sum(row.retry_count for row in rows),
        input_tokens=bucket.input_tokens,
        output_tokens=bucket.output_tokens,
        total_tokens=bucket.total_tokens,
        cached_input_tokens=bucket.cached_input_tokens,
        reasoning_tokens=bucket.reasoning_tokens,
        estimated_cost=bucket.estimated_cost,
        actual_cost=bucket.actual_cost,
        reported_executions=bucket.reported_executions,
        estimated_executions=bucket.estimated_executions,
        unavailable_executions=bucket.unavailable_executions,
    )


def _group(rows: list[GenerationExecution], key_fn) -> list[UsageBucket]:
    groups: dict[str, list[GenerationExecution]] = defaultdict(list)
    for row in rows:
        groups[str(key_fn(row))].append(row)
    return sorted(
        (_bucket_from(group, key) for key, group in groups.items()),
        key=lambda bucket: (-bucket.executions, bucket.key),
    )


def record_usage(
    db: Session,
    execution: GenerationExecution,
    *,
    provider_kind: ProviderKind,
    model: str,
    provider_usage,
    provider_id: int | None,
    prompt_text: str | None = None,
    output_text: str | None = None,
) -> TokenUsage:
    settings = get_settings()
    input_tokens = provider_usage.input_tokens if provider_usage else None
    output_tokens = provider_usage.output_tokens if provider_usage else None
    source = provider_usage.source if provider_usage else UsageSource.UNAVAILABLE
    cached = provider_usage.cached_input_tokens if provider_usage else None
    reasoning = provider_usage.reasoning_tokens if provider_usage else None
    actual_cost = provider_usage.actual_cost if provider_usage else None
    provider_metadata = provider_usage.metadata if provider_usage else {}

    if (
        settings.estimate_missing_tokens
        and input_tokens is None
        and output_tokens is None
    ):
        input_tokens = max(1, len(prompt_text or "") // 4) if prompt_text else None
        output_tokens = max(1, len(output_text or "") // 4) if output_text else None
        if input_tokens is not None or output_tokens is not None:
            source = UsageSource.LOCALLY_ESTIMATED

    total_tokens = (
        input_tokens + output_tokens
        if input_tokens is not None and output_tokens is not None
        else None
    )
    cost = estimate_cost(
        db,
        provider_id=provider_id,
        provider_kind=provider_kind,
        model=model,
        usage=provider_usage or ProviderUsage(),
    )

    usage = TokenUsage(
        execution_id=execution.id,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        cached_input_tokens=cached,
        reasoning_tokens=reasoning,
        estimated_input_cost=cost.input_cost,
        estimated_output_cost=cost.output_cost,
        actual_cost=actual_cost,
        currency=provider_usage.currency if provider_usage else "USD",
        usage_source=source,
        pricing_snapshot=cost.pricing_snapshot,
        pricing_version=cost.pricing_version,
        provider_metadata=provider_metadata,
    )
    db.add(usage)
    execution.usage = usage
    return usage


class UsageService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _query(self):
        return select(GenerationExecution).options(selectinload(GenerationExecution.usage))

    def _filter_dates(self, statement, date_from: date | None, date_to: date | None):
        if date_from:
            statement = statement.where(
                GenerationExecution.created_at >= datetime.combine(date_from, time.min, tzinfo=UTC)
            )
        if date_to:
            statement = statement.where(
                GenerationExecution.created_at < datetime.combine(date_to, time.max, tzinfo=UTC)
            )
        return statement

    def article_usage(self, article_id: int) -> ArticleUsage:
        rows = list(
            self.db.scalars(
                self._query().where(GenerationExecution.article_id == article_id)
                .order_by(GenerationExecution.created_at.desc())
            )
        )
        recent = []
        for row in rows[:20]:
            usage = row.usage
            recent.append(
                {
                    "execution_id": row.id,
                    "task_type": row.task_type,
                    "provider": row.provider,
                    "model_identifier": row.model_identifier,
                    "status": row.status,
                    "input_tokens": usage.input_tokens if usage else None,
                    "output_tokens": usage.output_tokens if usage else None,
                    "usage_source": usage.usage_source if usage else "unavailable",
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                    "trace_id": row.trace_id,
                }
            )
        return ArticleUsage(
            article_id=article_id,
            totals=_totals(rows),
            by_task=_group(rows, lambda row: row.task_type),
            by_provider=_group(rows, lambda row: row.provider),
            by_model=_group(rows, lambda row: row.model_identifier),
            recent_executions=recent,
        )

    def summary(
        self,
        *,
        project_id: int | None = None,
        article_id: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> UsageSummary:
        statement = self._query().order_by(GenerationExecution.created_at.desc())
        if article_id is not None:
            statement = statement.where(GenerationExecution.article_id == article_id)
            scope = "article"
        elif project_id is not None:
            statement = statement.where(GenerationExecution.project_id == project_id)
            scope = "project"
        else:
            scope = "all"
        statement = self._filter_dates(statement, date_from, date_to)
        rows = list(self.db.scalars(statement))
        by_project = []
        if project_id is None and article_id is None:
            by_project = _group(rows, lambda row: row.project_id)
        by_article = []
        if article_id is None:
            by_article = _group(
                rows, lambda row: row.article_id if row.article_id is not None else "unassigned"
            )
        return UsageSummary(
            scope=scope,
            project_id=project_id,
            article_id=article_id,
            date_from=date_from,
            date_to=date_to,
            totals=_totals(rows),
            by_task=_group(rows, lambda row: row.task_type),
            by_provider=_group(rows, lambda row: row.provider),
            by_model=_group(rows, lambda row: row.model_identifier),
            by_project=by_project,
            by_article=by_article,
        )

    @staticmethod
    def execution_usage_dict(execution: GenerationExecution) -> dict[str, Any] | None:
        usage = execution.usage
        if usage is None:
            return None
        return {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "total_tokens": usage.total_tokens,
            "cached_input_tokens": usage.cached_input_tokens,
            "reasoning_tokens": usage.reasoning_tokens,
            "estimated_input_cost": usage.estimated_input_cost,
            "estimated_output_cost": usage.estimated_output_cost,
            "actual_cost": usage.actual_cost,
            "currency": usage.currency,
            "usage_source": usage.usage_source,
            "pricing_version": usage.pricing_version,
        }
