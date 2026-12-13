from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import ProviderKind, TaskType
from app.schemas.common import APIModel


class ProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: ProviderKind
    base_url: str = Field(min_length=1, max_length=500)
    api_key: str | None = None
    enabled: bool = True
    is_default: bool = False
    capabilities: dict = Field(default_factory=dict)
    notes: str = ""


class ProviderUpdate(BaseModel):
    name: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    enabled: bool | None = None
    is_default: bool | None = None
    capabilities: dict | None = None
    notes: str | None = None


class ProviderRead(APIModel):
    id: int
    name: str
    kind: ProviderKind
    base_url: str
    enabled: bool
    is_default: bool
    capabilities: dict
    notes: str
    has_api_key: bool
    created_at: datetime
    updated_at: datetime


class ProviderTestRequest(BaseModel):
    provider_id: int | None = None
    kind: ProviderKind | None = None
    base_url: str | None = None
    api_key: str | None = None
    model_identifier: str | None = None


class ProviderTestResult(APIModel):
    ok: bool
    message: str
    latency_ms: float | None = None
    models_found: int = 0
    details: dict = Field(default_factory=dict)


class ModelRead(APIModel):
    id: int
    provider_id: int
    model_id: str
    display_name: str
    context_window: int | None = None
    capabilities: dict
    enabled: bool
    input_cost_per_million: float | None = None
    output_cost_per_million: float | None = None


class ModelDiscoverRequest(BaseModel):
    provider_id: int


class TaskModelConfigUpsert(BaseModel):
    task_type: TaskType
    provider_id: int
    model_identifier: str = Field(min_length=1, max_length=300)
    system_instructions: str = ""
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    max_output_tokens: int | None = Field(default=None, gt=0)
    timeout_seconds: float = Field(default=120, gt=0, le=1200)
    max_retries: int = Field(default=2, ge=0, le=5)
    stream: bool = False
    extra_parameters: dict = Field(default_factory=dict)


class TaskModelConfigRead(APIModel):
    id: int
    task_type: TaskType
    provider_id: int
    model_identifier: str
    system_instructions: str
    temperature: float | None
    top_p: float | None
    max_output_tokens: int | None
    timeout_seconds: float
    max_retries: int
    stream: bool
    extra_parameters: dict
    provider_name: str | None = None
    provider_kind: ProviderKind | None = None
