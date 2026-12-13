from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import ProjectStatus
from app.schemas.articles import ArticleSummary
from app.schemas.common import APIModel


class ProjectSettingsUpdate(BaseModel):
    writing_preferences: dict = Field(default_factory=dict)
    metadata_preferences: dict = Field(default_factory=dict)
    allow_draft_export: bool = False
    local_compute_cost_per_1k_tokens: float | None = None


class ProjectSettingsRead(APIModel):
    id: int
    writing_preferences: dict
    metadata_preferences: dict
    allow_draft_export: bool
    local_compute_cost_per_1k_tokens: float | None


class ProjectCreate(BaseModel):
    topic: str = Field(min_length=3, max_length=300)
    content_type: str = Field(min_length=2, max_length=80)
    technology_stack: str = ""
    target_audience: str = ""
    skill_level: str = "intermediate"
    context: str = ""
    learning_objectives: str = ""
    prerequisites: str = ""
    desired_length: str = ""
    technical_depth: str = ""
    writing_style: str = ""
    final_deliverable: str = ""
    seo_requested: bool = False
    settings: ProjectSettingsUpdate | None = None


class ProjectUpdate(BaseModel):
    topic: str | None = Field(default=None, min_length=3, max_length=300)
    content_type: str | None = None
    technology_stack: str | None = None
    target_audience: str | None = None
    skill_level: str | None = None
    context: str | None = None
    learning_objectives: str | None = None
    prerequisites: str | None = None
    desired_length: str | None = None
    technical_depth: str | None = None
    writing_style: str | None = None
    final_deliverable: str | None = None
    seo_requested: bool | None = None
    status: ProjectStatus | None = None
    settings: ProjectSettingsUpdate | None = None


class ProjectRead(APIModel):
    id: int
    topic: str
    content_type: str
    technology_stack: str
    target_audience: str
    skill_level: str
    context: str
    learning_objectives: str
    prerequisites: str
    desired_length: str
    technical_depth: str
    writing_style: str
    final_deliverable: str
    seo_requested: bool
    status: ProjectStatus
    safety_status: str
    research_summary: str = ""
    last_activity_at: datetime
    created_at: datetime
    updated_at: datetime
    settings: ProjectSettingsRead | None = None


class ProjectSummary(ProjectRead):
    latest_prompt_version: int | None = None
    approved_prompt_version: int | None = None
    article_id: int | None = None
    article_title: str | None = None
    article_version_count: int = 0
    article_count: int = 0
    finalized_article_count: int = 0
    articles: list[ArticleSummary] = Field(default_factory=list)
    review_count: int = 0
    execution_count: int = 0
    total_tokens: int | None = None


class ProjectList(APIModel):
    items: list[ProjectSummary]
    total: int
    limit: int
    offset: int
