from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import APIModel, SafetyResultSchema


class ResearchSourceCreate(BaseModel):
    url: str = Field(default="", max_length=2000)
    title: str = Field(default="", max_length=500)
    excerpt: str = Field(default="", max_length=20_000)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ResearchSourceRead(APIModel):
    id: int
    project_id: int
    url: str
    title: str
    excerpt: str
    retrieved_at: datetime | None
    safety_decision: str
    metadata_json: dict[str, Any]
    created_at: datetime


class ResearchSynthesisRequest(BaseModel):
    instructions: str = ""
    source_ids: list[int] = Field(default_factory=list)


class ResearchSynthesisResponse(BaseModel):
    project_id: int
    summary: str
    source_count: int
    execution_id: int
    safety: SafetyResultSchema


class MetadataGenerateRequest(BaseModel):
    article_id: int | None = None
    instructions: str = ""


class MetadataResponse(BaseModel):
    article_id: int
    metadata: dict[str, Any]
    execution_id: int
    safety: SafetyResultSchema
