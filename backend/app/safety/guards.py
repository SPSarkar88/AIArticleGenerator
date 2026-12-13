from __future__ import annotations

from dataclasses import dataclass

from app.safety.policy import SafetyResult


@dataclass(slots=True)
class SafetyViolation(Exception):
    result: SafetyResult
    event_id: int | None = None

    def __post_init__(self) -> None:
        message = (
            "This request was paused for safety review."
            if self.result.decision.value == "review"
            else "This request is not supported because it seeks prohibited explicit sexual content."
        )
        Exception.__init__(self, message)

    @property
    def decision(self) -> str:
        return self.result.decision.value

    @property
    def public_message(self) -> str:
        if self.result.decision.value == "review":
            return (
                "This request needs a safer reformulation or manual review before it can continue. "
                "Try a non-graphic, educational, clinical, or neutral framing."
            )
        return (
            "This request seeks explicit sexual material, which this application does not support. "
            "A non-graphic educational, clinical, or technical alternative may be acceptable."
        )
