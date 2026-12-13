from __future__ import annotations

from enum import StrEnum


class ProjectStatus(StrEnum):
    DRAFT = "draft"
    PROMPT_GENERATED = "prompt_generated"
    PROMPT_APPROVED = "prompt_approved"
    GENERATING = "generating"
    ARTICLE_GENERATED = "article_generated"
    EDITING = "editing"
    REVIEW_PENDING = "review_pending"
    REVIEW_COMPLETED = "review_completed"
    SAFETY_CHECK_FAILED = "safety_check_failed"
    FINALIZED = "finalized"


class PromptVersionStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    SUPERSEDED = "superseded"


class PromptVersionSource(StrEnum):
    GENERATED = "generated"
    EDITED = "edited"
    REFINED = "refined"
    RESTORED = "restored"


class ArticleVersionSource(StrEnum):
    GENERATED = "generated"
    EDITED = "edited"
    SECTION_REGENERATED = "section_regenerated"
    REVIEW_APPLIED = "review_applied"
    RESTORED = "restored"


class ProviderKind(StrEnum):
    OLLAMA = "ollama"
    OPENROUTER = "openrouter"
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    GOOGLE = "google"


class TaskType(StrEnum):
    PROMPT_GENERATION = "prompt_generation"
    PROMPT_REFINEMENT = "prompt_refinement"
    OUTLINE_GENERATION = "outline_generation"
    ARTICLE_WRITING = "article_writing"
    SECTION_REGENERATION = "section_regeneration"
    ARTICLE_REVIEW = "article_review"
    SAFETY_CLASSIFICATION = "safety_classification"
    RESEARCH_SYNTHESIS = "research_synthesis"
    METADATA_GENERATION = "metadata_generation"


class ExecutionStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PARTIAL = "partial"


class UsageSource(StrEnum):
    PROVIDER_REPORTED = "provider_reported"
    LOCALLY_ESTIMATED = "estimated"
    UNAVAILABLE = "unavailable"


class SafetyDecision(StrEnum):
    ALLOW = "allow"
    REVIEW = "review"
    BLOCK = "block"


class SafetyStage(StrEnum):
    PROJECT_INPUT = "project_input"
    PROMPT = "prompt"
    PRE_GENERATION = "pre_generation"
    OUTPUT = "output"
    EDIT = "edit"
    REGENERATION = "regeneration"
    REVIEW = "review"
    EXPORT = "export"
    MODEL_CLASSIFIER = "model_classifier"


class FindingSeverity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class FindingStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EDITED = "edited"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class EvalRunStatus(StrEnum):
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
