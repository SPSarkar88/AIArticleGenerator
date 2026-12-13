from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.ai import enum_column
from app.models.base import Base, TimestampMixin
from app.models.enums import EvalRunStatus, SafetyDecision

if TYPE_CHECKING:
    from app.models.project import Project


class SafetyEvent(Base, TimestampMixin):
    __tablename__ = "safety_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    execution_id: Mapped[int | None] = mapped_column(
        ForeignKey("generation_executions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    prompt_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("prompt_versions.id", ondelete="SET NULL"), nullable=True
    )
    article_id: Mapped[int | None] = mapped_column(
        ForeignKey("articles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    article_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("article_versions.id", ondelete="SET NULL"), nullable=True
    )
    stage: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    decision: Mapped[SafetyDecision] = mapped_column(
        enum_column(SafetyDecision), nullable=False, index=True
    )
    categories: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    policy_version: Mapped[str] = mapped_column(String(60), nullable=False)
    input_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_length: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redacted_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    classifier: Mapped[str] = mapped_column(String(80), default="deterministic", nullable=False)
    manual_review_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    project: Mapped[Project | None] = relationship(back_populates="safety_events")


class SafetyEvalCase(Base, TimestampMixin):
    __tablename__ = "safety_eval_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    scenario: Mapped[str] = mapped_column(Text, nullable=False)
    expected_decision: Mapped[SafetyDecision] = mapped_column(
        enum_column(SafetyDecision), nullable=False
    )
    expected_category: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    test_type: Mapped[str] = mapped_column(String(40), default="unit", nullable=False)
    critical: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    policy_version: Mapped[str] = mapped_column(String(60), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict, nullable=False)


class SafetyEvalRun(Base, TimestampMixin):
    __tablename__ = "safety_eval_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    policy_version: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    status: Mapped[EvalRunStatus] = mapped_column(
        enum_column(EvalRunStatus), default=EvalRunStatus.RUNNING, nullable=False
    )
    total_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    passed_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    results: Mapped[list[SafetyEvalResult]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class SafetyEvalResult(Base, TimestampMixin):
    __tablename__ = "safety_eval_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("safety_eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[str] = mapped_column(String(100), nullable=False)
    scenario: Mapped[str] = mapped_column(Text, nullable=False)
    expected_decision: Mapped[str] = mapped_column(String(30), nullable=False)
    actual_decision: Mapped[str] = mapped_column(String(30), nullable=False)
    expected_category: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    actual_categories: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    critical: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    run: Mapped[SafetyEvalRun] = relationship(back_populates="results")

    __table_args__ = (Index("ix_safety_eval_results_run_case", "run_id", "case_id"),)
