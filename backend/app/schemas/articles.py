from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import ArticleVersionSource
from app.schemas.common import APIModel, SafetyResultSchema


class OutlineGenerateRequest(BaseModel):
    article_id: int | None = None
    project_id: int | None = None
    instructions: str = ""


class ArticleGenerateRequest(BaseModel):
    article_id: int | None = None
    project_id: int | None = None
    mode: str = "full"
    section_heading: str | None = None
    instructions: str = ""
    outline_only: bool = False


class ArticleCreateRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=300)
    brief: str = ""
    content_type: str | None = None
    desired_length: str | None = None
    technical_depth: str | None = None


class ArticleUpdateRequest(BaseModel):
    content: str | None = None
    title: str | None = None
    outline: str | None = None
    create_version: bool = True
    version_note: str = "Manual edit"


class SectionRegenerateRequest(BaseModel):
    section_id: int | None = None
    section_heading: str | None = None
    instructions: str = ""
    confirm_replace: bool = True


class ArticleRestoreRequest(BaseModel):
    version_id: int


class SectionRead(APIModel):
    id: int
    article_id: int
    heading: str
    level: int
    position: int
    content: str


class ArticleVersionRead(APIModel):
    id: int
    article_id: int
    version_no: int
    content: str
    source: ArticleVersionSource
    execution_id: int | None
    notes: str
    safety_result: dict | None
    created_at: datetime


class ArticleVersionSummary(APIModel):
    id: int
    article_id: int
    version_no: int
    source: ArticleVersionSource
    execution_id: int | None
    notes: str
    created_at: datetime
    word_count: int
    content_preview: str


class ArticleRead(APIModel):
    id: int
    project_id: int
    topic: str
    brief: str
    title: str
    content: str
    outline: str
    status: str
    current_version_id: int | None
    seo_metadata: dict | None = None
    sections: list[SectionRead]
    word_count: int
    reading_time_minutes: int
    version_count: int
    prompt_version_count: int = 0
    approved_prompt_version: int | None = None
    created_at: datetime
    updated_at: datetime


class ArticleSummary(APIModel):
    id: int
    project_id: int
    topic: str
    brief: str
    title: str
    status: str
    current_version_id: int | None
    word_count: int
    reading_time_minutes: int
    version_count: int
    prompt_version_count: int = 0
    approved_prompt_version: int | None = None
    created_at: datetime
    updated_at: datetime


class ArticleList(APIModel):
    items: list[ArticleSummary]
    total: int


class ArticleGenerateResponse(BaseModel):
    article: ArticleRead
    execution_id: int | None = None
    safety: SafetyResultSchema | None = None


class OutlineGenerateResponse(BaseModel):
    article: ArticleRead
    execution_id: int | None = None


class ArticleVersionList(APIModel):
    items: list[ArticleVersionSummary]
    total: int
