from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.ai import enum_column
from app.models.base import Base, TimestampMixin
from app.models.enums import FindingSeverity, FindingStatus, ReviewStatus

if TYPE_CHECKING:
    from app.models.project import Article, Project


class ArticleReview(Base, TimestampMixin):
    __tablename__ = "article_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    article_id: Mapped[int] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    article_version_id: Mapped[int] = mapped_column(
        ForeignKey("article_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    execution_id: Mapped[int | None] = mapped_column(
        ForeignKey("generation_executions.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(60), nullable=False)
    model_identifier: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[ReviewStatus] = mapped_column(
        enum_column(ReviewStatus), default=ReviewStatus.PENDING, nullable=False
    )
    overall_assessment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    strengths: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    missing_topics: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    recommendations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    category_scores: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    raw_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    safety_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    article: Mapped[Article] = relationship(back_populates="reviews")
    findings: Mapped[list[ReviewFinding]] = relationship(
        back_populates="review", cascade="all, delete-orphan", order_by="ReviewFinding.id"
    )

    __table_args__ = (
        Index("ix_reviews_article_version", "article_id", "article_version_id"),
    )


class ReviewFinding(Base, TimestampMixin):
    __tablename__ = "review_findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    review_id: Mapped[int] = mapped_column(
        ForeignKey("article_reviews.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    severity: Mapped[FindingSeverity] = mapped_column(
        enum_column(FindingSeverity), nullable=False, default=FindingSeverity.MEDIUM
    )
    affected_section: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_correction: Mapped[str] = mapped_column(Text, default="", nullable=False)
    original_excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[FindingStatus] = mapped_column(
        enum_column(FindingStatus), default=FindingStatus.PENDING, nullable=False
    )
    edited_correction: Mapped[str | None] = mapped_column(Text, nullable=True)

    review: Mapped[ArticleReview] = relationship(back_populates="findings")


class ResearchSource(Base, TimestampMixin):
    __tablename__ = "research_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(String(2000), nullable=False)
    title: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    safety_decision: Mapped[str] = mapped_column(String(30), default="allow", nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict, nullable=False)

    project: Mapped[Project] = relationship(back_populates="research_sources")
