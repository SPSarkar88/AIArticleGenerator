from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import ProviderKind, TaskType

if TYPE_CHECKING:
    from app.models.project import Project


def enum_column(enum_cls, length: int = 60):
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=length,
        values_callable=lambda members: [member.value for member in members],
    )


class AIProvider(Base, TimestampMixin):
    __tablename__ = "ai_providers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    kind: Mapped[ProviderKind] = mapped_column(enum_column(ProviderKind), nullable=False)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    capabilities: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    models: Mapped[list[AIModel]] = relationship(
        back_populates="provider", cascade="all, delete-orphan"
    )
    task_configurations: Mapped[list[TaskModelConfiguration]] = relationship(
        back_populates="provider"
    )

    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key_encrypted)


class AIModel(Base, TimestampMixin):
    __tablename__ = "ai_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("ai_providers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_id: Mapped[str] = mapped_column(String(300), nullable=False)
    display_name: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    context_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    capabilities: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    input_cost_per_million: Mapped[float | None] = mapped_column(Float, nullable=True)
    output_cost_per_million: Mapped[float | None] = mapped_column(Float, nullable=True)

    provider: Mapped[AIProvider] = relationship(back_populates="models")

    __table_args__ = (
        UniqueConstraint("provider_id", "model_id", name="uq_ai_models_provider_model"),
    )


class TaskModelConfiguration(Base, TimestampMixin):
    __tablename__ = "task_model_configurations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_type: Mapped[TaskType] = mapped_column(
        enum_column(TaskType), nullable=False, unique=True, index=True
    )
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("ai_providers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    model_identifier: Mapped[str] = mapped_column(String(300), nullable=False)
    system_instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    temperature: Mapped[float | None] = mapped_column(Float, nullable=True)
    top_p: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timeout_seconds: Mapped[float] = mapped_column(Float, default=120.0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    stream: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    extra_parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    provider: Mapped[AIProvider] = relationship(back_populates="task_configurations")


class GenerationExecution(Base, TimestampMixin):
    __tablename__ = "generation_executions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    article_id: Mapped[int | None] = mapped_column(
        ForeignKey("articles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    article_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("article_versions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    prompt_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("prompt_versions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    review_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    task_type: Mapped[TaskType] = mapped_column(
        enum_column(TaskType), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    model_identifier: Mapped[str] = mapped_column(String(300), nullable=False)
    configuration_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)
    finish_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    provider_request_id: Mapped[str | None] = mapped_column(String(300), nullable=True)
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(200), nullable=True, unique=True)
    input_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_char_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_char_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    partial_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship(back_populates="executions")
    usage: Mapped[TokenUsage | None] = relationship(
        back_populates="execution", cascade="all, delete-orphan", uselist=False
    )

    __table_args__ = (Index("ix_executions_project_started", "project_id", "started_at"),)


class TokenUsage(Base, TimestampMixin):
    __tablename__ = "token_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    execution_id: Mapped[int] = mapped_column(
        ForeignKey("generation_executions.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached_input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reasoning_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_input_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_output_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD", nullable=False)
    usage_source: Mapped[str] = mapped_column(String(30), default="unavailable", nullable=False)
    pricing_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    pricing_version: Mapped[str | None] = mapped_column(String(60), nullable=True)
    provider_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    execution: Mapped[GenerationExecution] = relationship(back_populates="usage")
