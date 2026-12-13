from __future__ import annotations

import hashlib

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.ai import GenerationExecution
from app.models.enums import (
    ProjectStatus,
    PromptVersionStatus,
    SafetyDecision,
    SafetyStage,
)
from app.models.project import Article, Project, PromptVersion
from app.models.safety import SafetyEvent
from app.safety.classifier import ModelSafetyClassifier
from app.safety.guards import SafetyViolation
from app.safety.policy import POLICY_VERSION, SafetyPolicy, SafetyResult
from app.schemas.usage import SafetyStatusResponse


def _combined_project_text(project: Project) -> str:
    return "\n".join(
        [
            f"Topic: {project.topic}",
            f"Content type: {project.content_type}",
            f"Technology stack: {project.technology_stack}",
            f"Target audience: {project.target_audience}",
            f"Skill level: {project.skill_level}",
            f"Context: {project.context}",
            f"Learning objectives: {project.learning_objectives}",
            f"Prerequisites: {project.prerequisites}",
            f"Desired length: {project.desired_length}",
            f"Technical depth: {project.technical_depth}",
            f"Writing style: {project.writing_style}",
            f"Final deliverable: {project.final_deliverable}",
        ]
    )


class SafetyService:
    def __init__(self, db: Session, policy: SafetyPolicy | None = None) -> None:
        self.db = db
        self.policy = policy or SafetyPolicy()
        self.classifier = ModelSafetyClassifier(db, self.policy)

    async def evaluate(
        self,
        text: str,
        *,
        stage: SafetyStage | str,
        project_id: int | None = None,
        execution_id: int | None = None,
        article_id: int | None = None,
        article_version_id: int | None = None,
        prompt_version_id: int | None = None,
        context: str | None = None,
        use_model_classifier: bool = True,
    ) -> tuple[SafetyResult, SafetyEvent]:
        stage_value = stage.value if isinstance(stage, SafetyStage) else str(stage)
        deterministic = self.policy.classify(text, stage=stage_value, context=context)
        result = deterministic
        if (
            use_model_classifier
            and deterministic.decision is SafetyDecision.REVIEW
            and project_id is not None
        ):
            result = await self.classifier.classify(
                text,
                project_id=project_id,
                stage=SafetyStage(stage_value),
                deterministic=deterministic,
            )

        event = SafetyEvent(
            project_id=project_id,
            execution_id=execution_id,
            prompt_version_id=prompt_version_id,
            article_id=article_id,
            article_version_id=article_version_id,
            stage=stage_value,
            decision=result.decision,
            categories=result.categories,
            reason=result.reason,
            confidence=result.confidence,
            policy_version=result.policy_version or POLICY_VERSION,
            input_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            input_length=len(text),
            redacted_excerpt=None,
            classifier=result.classifier,
            manual_review_required=result.manual_review_required,
        )
        self.db.add(event)
        if project_id is not None:
            project = self.db.get(Project, project_id)
            if project is not None:
                project.safety_status = result.decision.value
                if result.decision is SafetyDecision.BLOCK:
                    project.status = ProjectStatus.SAFETY_CHECK_FAILED
        self.db.flush()
        return result, event

    async def evaluate_project(self, project: Project) -> tuple[SafetyResult, SafetyEvent]:
        return await self.evaluate(
            _combined_project_text(project),
            stage=SafetyStage.PROJECT_INPUT,
            project_id=project.id,
        )

    async def evaluate_prompt(
        self,
        *,
        project_id: int,
        prompt: str,
        prompt_version_id: int | None = None,
        stage: SafetyStage = SafetyStage.PROMPT,
    ) -> tuple[SafetyResult, SafetyEvent]:
        return await self.evaluate(
            prompt,
            stage=stage,
            project_id=project_id,
            prompt_version_id=prompt_version_id,
        )

    async def evaluate_output(
        self,
        *,
        project_id: int,
        text: str,
        execution_id: int | None,
        article_id: int | None = None,
        article_version_id: int | None = None,
        stage: SafetyStage = SafetyStage.OUTPUT,
    ) -> tuple[SafetyResult, SafetyEvent]:
        return await self.evaluate(
            text,
            stage=stage,
            project_id=project_id,
            execution_id=execution_id,
            article_id=article_id,
            article_version_id=article_version_id,
        )

    @staticmethod
    def raise_if_blocked(result: SafetyResult, event: SafetyEvent) -> None:
        if result.decision is not SafetyDecision.ALLOW:
            raise SafetyViolation(result=result, event_id=event.id)

    async def enforce(
        self,
        text: str,
        *,
        stage: SafetyStage | str,
        project_id: int | None = None,
        execution_id: int | None = None,
        article_id: int | None = None,
        article_version_id: int | None = None,
        prompt_version_id: int | None = None,
        context: str | None = None,
    ) -> tuple[SafetyResult, SafetyEvent]:
        result, event = await self.evaluate(
            text,
            stage=stage,
            project_id=project_id,
            execution_id=execution_id,
            article_id=article_id,
            article_version_id=article_version_id,
            prompt_version_id=prompt_version_id,
            context=context,
        )
        self.raise_if_blocked(result, event)
        return result, event

    def latest_events(self, project_id: int, limit: int = 20) -> list[SafetyEvent]:
        return list(
            self.db.scalars(
                select(SafetyEvent)
                .where(SafetyEvent.project_id == project_id)
                .order_by(SafetyEvent.created_at.desc(), SafetyEvent.id.desc())
                .limit(limit)
            )
        )

    def status(self, project_id: int, article_id: int | None = None) -> SafetyStatusResponse:
        project = self.db.get(Project, project_id)
        if project is None:
            from app.services.errors import NotFoundError

            raise NotFoundError("Project not found.")
        events = self.latest_events(project_id, limit=100)
        latest = events[0] if events else None
        latest_allow_id = max(
            (event.id for event in events if event.decision is SafetyDecision.ALLOW), default=0
        )
        unresolved = sum(
            1
            for event in events
            if event.id > latest_allow_id and event.decision is not SafetyDecision.ALLOW
        )
        reasons: list[str] = []
        article: Article | None = None
        if article_id is not None:
            article = self.db.get(Article, article_id)
            if article is None or article.project_id != project_id:
                from app.services.errors import NotFoundError

                raise NotFoundError("Article not found for this project.")
        approved_prompt = None
        if article is not None:
            approved_prompt = self.db.scalar(
                select(PromptVersion).where(
                    PromptVersion.article_id == article.id,
                    PromptVersion.status == PromptVersionStatus.APPROVED,
                )
            )
        else:
            approved_prompt = self.db.scalar(
                select(PromptVersion).where(
                    PromptVersion.project_id == project_id,
                    PromptVersion.status == PromptVersionStatus.APPROVED,
                )
            )
        if article is not None:
            if article.status != "finalized":
                reasons.append("Article is not finalized.")
            if approved_prompt is None:
                reasons.append("No prompt version is approved for this article.")
            if not article.content.strip():
                reasons.append("No article content is available.")
        else:
            articles = list(
                self.db.scalars(select(Article).where(Article.project_id == project_id))
            )
            if not articles or any(item.status != "finalized" for item in articles):
                reasons.append("Project is not finalized.")
            if approved_prompt is None:
                reasons.append("No prompt version is approved.")
            if not articles or any(not item.content.strip() for item in articles):
                reasons.append("No article content is available.")
        if latest is not None and latest.decision is not SafetyDecision.ALLOW:
            reasons.append(f"The latest safety decision is {latest.decision.value}.")
        if unresolved:
            reasons.append(f"{unresolved} unresolved safety block(s) remain.")
        return SafetyStatusResponse(
            project_id=project.id,
            article_id=article.id if article is not None else None,
            project_status=project.status.value,
            latest_decision=latest.decision if latest else None,
            latest_event=latest,
            unresolved_blocks=unresolved,
            export_ready=not reasons,
            reasons=reasons,
        )

    async def check_export(self, project: Project, article: Article, allow_draft: bool) -> tuple[SafetyResult, SafetyEvent, list[str]]:
        result, event = await self.evaluate(
            article.content,
            stage=SafetyStage.EXPORT,
            project_id=project.id,
            article_id=article.id,
            article_version_id=article.current_version_id,
        )
        reasons: list[str] = []
        if result.decision is not SafetyDecision.ALLOW:
            reasons.append(f"Export safety check returned {result.decision.value}.")
        if not allow_draft and article.status != "finalized":
            reasons.append("Finalize the article before exporting.")
        approved_prompt = self.db.scalar(
            select(PromptVersion).where(
                PromptVersion.article_id == article.id,
                PromptVersion.status == PromptVersionStatus.APPROVED,
            )
        )
        if approved_prompt is None:
            approved_prompt = self.db.scalar(
                select(PromptVersion).where(
                    PromptVersion.project_id == project.id,
                    PromptVersion.article_id.is_(None),
                    PromptVersion.status == PromptVersionStatus.APPROVED,
                )
            )
        if approved_prompt is None:
            reasons.append("No approved prompt version exists for this article.")
        if article.current_version_id is None or not article.content.strip():
            reasons.append("Article has no saved version.")
        return result, event, reasons

    async def pending_safety_execution_count(self, project_id: int) -> int:
        return int(
            self.db.scalar(
                select(func.count(GenerationExecution.id)).where(
                    GenerationExecution.project_id == project_id,
                    GenerationExecution.task_type == "safety_classification",
                )
            )
            or 0
        )
