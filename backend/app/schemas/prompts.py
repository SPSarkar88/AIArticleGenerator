from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import PromptVersionSource, PromptVersionStatus
from app.schemas.common import APIModel


class PromptGenerateRequest(BaseModel):
    article_id: int | None = None
    project_id: int | None = None
    template_id: int | None = None
    instructions: str = ""


class PromptRefineRequest(BaseModel):
    article_id: int | None = None
    project_id: int | None = None
    base_version_id: int
    instructions: str = ""


class PromptSaveRequest(BaseModel):
    article_id: int | None = None
    project_id: int | None = None
    content: str = Field(min_length=1)
    source: PromptVersionSource = PromptVersionSource.EDITED
    notes: str = ""


class PromptRestoreRequest(BaseModel):
    article_id: int | None = None
    project_id: int | None = None
    version_id: int


class PromptApproveRequest(BaseModel):
    version_id: int
    article_id: int | None = None
    project_id: int | None = None


class PromptTemplateRead(APIModel):
    id: int
    name: str
    description: str
    content: str
    is_default: bool
    is_builtin: bool


class PromptVersionRead(APIModel):
    id: int
    project_id: int
    article_id: int | None = None
    version_no: int
    content: str
    source: PromptVersionSource
    status: PromptVersionStatus
    parent_version_id: int | None
    execution_id: int | None
    safety_result: dict | None
    analysis: dict | None
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PromptVersionSummary(APIModel):
    id: int
    project_id: int
    article_id: int | None = None
    version_no: int
    source: PromptVersionSource
    status: PromptVersionStatus
    parent_version_id: int | None
    execution_id: int | None
    safety_result: dict | None
    analysis: dict | None
    approved_at: datetime | None
    created_at: datetime
    content_preview: str


class PromptGenerateResponse(BaseModel):
    prompt: PromptVersionRead
    execution_id: int | None = None


class PromptCompareResponse(BaseModel):
    left: PromptVersionRead
    right: PromptVersionRead
    changed_lines: int
