from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import SafetyDecision


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SafetyResultSchema(APIModel):
    decision: SafetyDecision
    categories: list[str] = Field(default_factory=list)
    reason: str
    confidence: float = Field(ge=0, le=1)
    policy_version: str
    classifier: str = "deterministic"
    manual_review_required: bool = False


class Message(APIModel):
    message: str


class Pagination(APIModel):
    total: int
    limit: int
    offset: int


class StatusResponse(APIModel):
    status: str
    message: str | None = None


class ExecutionRead(APIModel):
    id: int
    project_id: int
    article_id: int | None = None
    article_version_id: int | None = None
    prompt_version_id: int | None = None
    task_type: str
    provider: str
    model_identifier: str
    status: str
    finish_reason: str | None = None
    trace_id: str
    input_char_count: int | None = None
    output_char_count: int | None = None
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    usage: dict[str, Any] | None = None
