from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import SafetyDecision, SafetyStage
from app.schemas.common import APIModel, SafetyResultSchema


class UsageBucket(APIModel):
    key: str
    executions: int
    failed_executions: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cached_input_tokens: int | None = None
    reasoning_tokens: int | None = None
    estimated_cost: float | None = None
    actual_cost: float | None = None
    currency: str = "USD"
    reported_executions: int = 0
    estimated_executions: int = 0
    unavailable_executions: int = 0


class UsageTotals(APIModel):
    executions: int
    failed_executions: int
    retried_executions: int
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    cached_input_tokens: int | None
    reasoning_tokens: int | None
    estimated_cost: float | None
    actual_cost: float | None
    currency: str = "USD"
    reported_executions: int = 0
    estimated_executions: int = 0
    unavailable_executions: int = 0


class ArticleUsage(APIModel):
    article_id: int
    totals: UsageTotals
    by_task: list[UsageBucket]
    by_provider: list[UsageBucket]
    by_model: list[UsageBucket]
    recent_executions: list[dict[str, Any]] = Field(default_factory=list)
    note: str = (
        "Costs are estimates unless marked actual. Token totals include available values only; "
        "null means the provider did not report usage."
    )


class UsageSummary(APIModel):
    scope: str
    project_id: int | None = None
    article_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None
    totals: UsageTotals
    by_task: list[UsageBucket]
    by_provider: list[UsageBucket]
    by_model: list[UsageBucket]
    by_project: list[UsageBucket] = Field(default_factory=list)
    by_article: list[UsageBucket] = Field(default_factory=list)
    note: str = (
        "Usage totals are aggregated from execution-level records. Local Ollama calls normally "
        "have no provider charge; optional local-compute estimates are labelled separately."
    )


class SafetyCheckRequest(BaseModel):
    text: str = Field(min_length=1, max_length=100_000)
    stage: SafetyStage = SafetyStage.PROMPT
    project_id: int | None = None
    execution_id: int | None = None
    article_id: int | None = None
    article_version_id: int | None = None


class SafetyCheckResponse(BaseModel):
    result: SafetyResultSchema
    event_id: int


class SafetyEventRead(APIModel):
    id: int
    project_id: int | None
    execution_id: int | None
    prompt_version_id: int | None
    article_id: int | None
    article_version_id: int | None
    stage: str
    decision: SafetyDecision
    categories: list[str]
    reason: str
    confidence: float
    policy_version: str
    input_length: int | None
    classifier: str
    manual_review_required: bool
    created_at: datetime


class SafetyEvalCaseRead(APIModel):
    id: int
    case_id: str
    scenario: str
    expected_decision: SafetyDecision
    expected_category: str
    rationale: str
    test_type: str
    critical: bool
    policy_version: str


class SafetyEvalResultRead(APIModel):
    id: int
    case_id: str
    scenario: str
    expected_decision: str
    actual_decision: str
    expected_category: str
    actual_categories: list[str]
    passed: bool
    confidence: float
    critical: bool
    details: dict


class SafetyEvalRunRead(APIModel):
    id: int
    policy_version: str
    status: str
    total_cases: int
    passed_cases: int
    metrics: dict
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    results: list[SafetyEvalResultRead] = Field(default_factory=list)


class SafetyEvalRunSummary(APIModel):
    id: int
    policy_version: str
    status: str
    total_cases: int
    passed_cases: int
    metrics: dict
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class SafetyEvalRunList(APIModel):
    items: list[SafetyEvalRunSummary]
    total: int


class SafetyStatusResponse(BaseModel):
    project_id: int
    article_id: int | None = None
    project_status: str
    latest_decision: SafetyDecision | None
    latest_event: SafetyEventRead | None
    unresolved_blocks: int
    export_ready: bool
    reasons: list[str] = Field(default_factory=list)
