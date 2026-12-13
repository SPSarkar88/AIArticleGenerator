from __future__ import annotations

import json
import logging
from typing import Any

from app.ai.model_registry import ProviderConfigurationError
from app.ai.orchestrator import DuplicateExecutionError
from app.ai.providers.base import ProviderError
from app.safety.guards import SafetyViolation
from app.services.errors import ServiceError

logger = logging.getLogger("editorial.streaming")

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def stream_error_payload(exc: Exception) -> dict[str, Any]:
    """Map application errors to the same payload shape used by JSON handlers.

    Once an SSE response has started the HTTP status is already committed, so the
    status is carried inside the event for the client to reconstruct an ApiError.
    """

    if isinstance(exc, SafetyViolation):
        return {
            "status": 422,
            "error": "safety_policy",
            "decision": exc.result.decision.value,
            "message": exc.public_message,
            "categories": exc.result.categories,
            "reason": exc.result.reason,
            "confidence": exc.result.confidence,
            "policy_version": exc.result.policy_version,
            "event_id": exc.event_id,
            "manual_review_required": exc.result.manual_review_required,
        }
    if isinstance(exc, ServiceError):
        return {
            "status": exc.status_code,
            "error": exc.code,
            "message": str(exc),
            **exc.details,
        }
    if isinstance(exc, ProviderConfigurationError):
        return {
            "status": 409,
            "error": "provider_not_configured",
            "message": str(exc),
        }
    if isinstance(exc, DuplicateExecutionError):
        return {
            "status": 409,
            "error": "duplicate_execution",
            "message": str(exc),
        }
    if isinstance(exc, ProviderError):
        return {
            "status": 502,
            "error": exc.code,
            "message": str(exc),
            "retryable": exc.retryable,
        }
    logger.exception("Unhandled streaming error")
    return {
        "status": 500,
        "error": "stream_failed",
        "message": "The generation stream failed unexpectedly.",
    }
