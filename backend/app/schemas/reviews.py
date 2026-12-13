from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import FindingSeverity, FindingStatus, ReviewStatus
from app.schemas.common import APIModel, SafetyResultSchema


class ReviewGenerateRequest(BaseModel):
    article_id: int
    focus_areas: list[str] = Field(default_factory=list)
    instructions: str = ""


class ReviewFindingRead(APIModel):
    id: int
    review_id: int
    category: str
    severity: FindingSeverity
    affected_section: str
    explanation: str
    suggested_correction: str
    original_excerpt: str
    status: FindingStatus
    edited_correction: str | None


class ReviewRead(APIModel):
    id: int
    article_id: int
    article_version_id: int
    execution_id: int | None
    provider: str
    model_identifier: str
    status: ReviewStatus
    overall_assessment: str
    strengths: list[str]
    missing_topics: list[str]
    recommendations: list[str]
    category_scores: dict
    safety_result: dict | None
    findings: list[ReviewFindingRead]
    created_at: datetime
    updated_at: datetime


class ReviewGenerateResponse(BaseModel):
    review: ReviewRead
    execution_id: int | None = None
    safety: SafetyResultSchema | None = None


class FindingUpdate(BaseModel):
    status: FindingStatus | None = None
    edited_correction: str | None = None


class FindingsApplyRequest(BaseModel):
    finding_ids: list[int]
    corrections: dict[int, str] = Field(default_factory=dict)
    version_note: str = "Applied review findings"


class FindingsApplyResponse(BaseModel):
    article_version_id: int
    article: ArticleRead


class ReviewRewriteRequest(BaseModel):
    finding_ids: list[int] = Field(default_factory=list)
    corrections: dict[int, str] = Field(default_factory=dict)
    instructions: str = ""
    include_recommendations: bool = False
    version_note: str = "Rewrote article based on accepted review findings"


class ReviewRewriteResponse(BaseModel):
    article_version_id: int
    article: ArticleRead
    execution_id: int
    safety: SafetyResultSchema
    applied_finding_ids: list[int]


# Imported at the end to avoid a circular schema import at module import time.
from app.schemas.articles import ArticleRead  # noqa: E402

FindingsApplyResponse.model_rebuild()
ReviewRewriteResponse.model_rebuild()
