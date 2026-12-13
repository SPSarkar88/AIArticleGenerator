from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, utcnow
from app.models.enums import (
    ArticleVersionSource,
    ProjectStatus,
    PromptVersionSource,
    PromptVersionStatus,
)

if TYPE_CHECKING:
    from app.models.ai import GenerationExecution
    from app.models.content import ArticleReview, ResearchSource
    from app.models.safety import SafetyEvent


def enum_column(enum_cls, length: int = 60):
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=length,
        values_callable=lambda members: [member.value for member in members],
    )


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic: Mapped[str] = mapped_column(String(300), nullable=False)
    content_type: Mapped[str] = mapped_column(String(80), nullable=False)
    technology_stack: Mapped[str] = mapped_column(Text, default="", nullable=False)
    target_audience: Mapped[str] = mapped_column(Text, default="", nullable=False)
    skill_level: Mapped[str] = mapped_column(String(80), default="intermediate", nullable=False)
    context: Mapped[str] = mapped_column(Text, default="", nullable=False)
    learning_objectives: Mapped[str] = mapped_column(Text, default="", nullable=False)
    prerequisites: Mapped[str] = mapped_column(Text, default="", nullable=False)
    desired_length: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    technical_depth: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    writing_style: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    final_deliverable: Mapped[str] = mapped_column(Text, default="", nullable=False)
    seo_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[ProjectStatus] = mapped_column(
        enum_column(ProjectStatus), default=ProjectStatus.DRAFT, nullable=False, index=True
    )
    safety_status: Mapped[str] = mapped_column(String(30), default="allow", nullable=False)
    research_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    settings: Mapped[ProjectSettings | None] = relationship(
        back_populates="project", cascade="all, delete-orphan", uselist=False
    )
    prompt_versions: Mapped[list[PromptVersion]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    articles: Mapped[list[Article]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Article.id"
    )
    executions: Mapped[list[GenerationExecution]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    safety_events: Mapped[list[SafetyEvent]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    research_sources: Mapped[list[ResearchSource]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_projects_updated_at", "updated_at"),)


class ProjectSettings(Base, TimestampMixin):
    __tablename__ = "project_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    writing_preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    metadata_preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    allow_draft_export: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    local_compute_cost_per_1k_tokens: Mapped[float | None] = mapped_column(nullable=True)

    project: Mapped[Project] = relationship(back_populates="settings")


class PromptTemplate(Base, TimestampMixin):
    __tablename__ = "prompt_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class PromptVersion(Base, TimestampMixin):
    __tablename__ = "prompt_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Prompts are scoped to one article. Nullable only for legacy project-level
    # prompt versions created before articles became first-class.
    article_id: Mapped[int | None] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=True, index=True
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(enum_column(PromptVersionSource), nullable=False)
    status: Mapped[str] = mapped_column(
        enum_column(PromptVersionStatus), nullable=False, default=PromptVersionStatus.DRAFT
    )
    parent_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("prompt_versions.id", ondelete="SET NULL"), nullable=True
    )
    execution_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    safety_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    analysis: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship(back_populates="prompt_versions")
    article: Mapped[Article | None] = relationship(back_populates="prompt_versions")

    __table_args__ = (
        Index("ix_prompt_versions_article_version", "article_id", "version_no", unique=True),
    )


class Article(Base, TimestampMixin):
    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Per-article subject and brief. A project (series) can contain many articles,
    # each with its own topic, brief, prompt, outline, and versions.
    topic: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    brief: Mapped[str] = mapped_column(Text, default="", nullable=False)
    title: Mapped[str] = mapped_column(String(400), default="Untitled article", nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    outline: Mapped[str] = mapped_column(Text, default="", nullable=False)
    current_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="draft", nullable=False)
    seo_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    project: Mapped[Project] = relationship(back_populates="articles")
    versions: Mapped[list[ArticleVersion]] = relationship(
        back_populates="article", cascade="all, delete-orphan"
    )
    sections: Mapped[list[ArticleSection]] = relationship(
        back_populates="article", cascade="all, delete-orphan", order_by="ArticleSection.position"
    )
    reviews: Mapped[list[ArticleReview]] = relationship(
        back_populates="article", cascade="all, delete-orphan"
    )
    prompt_versions: Mapped[list[PromptVersion]] = relationship(
        back_populates="article",
        cascade="all, delete-orphan",
        order_by="PromptVersion.version_no",
    )

    __table_args__ = (Index("ix_articles_updated_at", "updated_at"),)

    @property
    def display_topic(self) -> str:
        return self.topic or (self.project.topic if self.project else "")

    @property
    def word_count(self) -> int:
        import re

        from app.services.frontmatter import strip_frontmatter

        return len(re.findall(r"\b[\w'-]+\b", strip_frontmatter(self.content or "")))

    @property
    def reading_time_minutes(self) -> int:
        return max(1, round(self.word_count / 220)) if self.word_count else 0

    @property
    def version_count(self) -> int:
        return len(self.versions)

    @property
    def approved_prompt_version(self) -> int | None:
        approved = [
            version.version_no
            for version in self.prompt_versions
            if version.status == PromptVersionStatus.APPROVED
        ]
        return max(approved) if approved else None

    @property
    def prompt_version_count(self) -> int:
        return len(self.prompt_versions)


class ArticleSection(Base, TimestampMixin):
    __tablename__ = "article_sections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    article_id: Mapped[int] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    heading: Mapped[str] = mapped_column(String(300), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)

    article: Mapped[Article] = relationship(back_populates="sections")


class ArticleVersion(Base, TimestampMixin):
    __tablename__ = "article_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    article_id: Mapped[int] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(enum_column(ArticleVersionSource), nullable=False)
    execution_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    safety_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    article: Mapped[Article] = relationship(back_populates="versions")

    __table_args__ = (
        Index("ix_article_versions_article_version", "article_id", "version_no", unique=True),
    )
