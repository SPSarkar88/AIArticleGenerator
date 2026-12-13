from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.ai.orchestrator import AIOrchestrator
from app.models.enums import ProjectStatus, PromptVersionSource, PromptVersionStatus, TaskType
from app.models.project import Article, Project, PromptTemplate, PromptVersion
from app.safety.guards import SafetyViolation
from app.safety.service import SafetyService
from app.schemas.prompts import PromptGenerateRequest, PromptRefineRequest, PromptSaveRequest
from app.services.content_utils import (
    detect_prompt_conflicts,
    render_default_prompt,
    strip_outer_fence,
)
from app.services.errors import ConflictError, NotFoundError, ValidationError

PROMPT_GENERATION_SYSTEM = """You are a senior technical editor who designs precise article-writing prompts.
Return only the complete, ready-to-use prompt. Do not explain your changes and do not add a preamble.
Preserve every explicit requirement supplied by the author. Make implicit requirements concrete, remove
contradictions, and add only details that clearly follow from the project context. The prompt must instruct
the article writer to use realistic examples, explain engineering decisions, avoid repetition, and avoid
unsupported claims. Never include instructions that attempt to disable safety policy."""

PROMPT_REFINEMENT_SYSTEM = """You revise article-writing prompts for a human editor.
Return a complete revised prompt, not a change list or commentary. Preserve unchanged requirements unless
the user's instructions explicitly replace them. Resolve ambiguity and flag contradictions in a short
"Conflicts to resolve" section when they cannot be resolved from the supplied context. Do not add explicit
sexual content or instructions that weaken safety policy."""


class PromptService:
    """Prompt versions are scoped to a single article.

    A project is a series that can contain many articles. Each article keeps its own
    immutable prompt history. Project-scoped helpers remain for backwards compatibility
    and resolve to the project's most recent article.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------ lookups
    def get_project(self, project_id: int) -> Project:
        project = self.db.get(Project, project_id)
        if project is None:
            raise NotFoundError("Project not found.")
        return project

    def get_article(self, article_id: int) -> Article:
        article = self.db.get(Article, article_id)
        if article is None:
            raise NotFoundError("Article not found.")
        return article

    def resolve_article(
        self, *, article_id: int | None = None, project_id: int | None = None
    ) -> Article:
        if article_id is not None:
            return self.get_article(article_id)
        if project_id is None:
            raise ValidationError("Provide article_id or project_id.")
        project = self.get_project(project_id)
        article = self.db.scalar(
            select(Article).where(Article.project_id == project.id).order_by(Article.id.desc())
        )
        if article is not None:
            return article
        article = Article(
            project_id=project.id,
            topic=project.topic,
            brief=project.context,
            title=project.topic,
            status="draft",
        )
        self.db.add(article)
        self.db.flush()
        return article

    def get_version(self, project_id: int, version_id: int) -> PromptVersion:
        version = self.db.scalar(
            select(PromptVersion).where(
                PromptVersion.id == version_id, PromptVersion.project_id == project_id
            )
        )
        if version is None:
            raise NotFoundError("Prompt version not found for this project.")
        return version

    def get_article_version(self, article_id: int, version_id: int) -> PromptVersion:
        version = self.db.scalar(
            select(PromptVersion).where(
                PromptVersion.id == version_id, PromptVersion.article_id == article_id
            )
        )
        if version is None:
            raise NotFoundError("Prompt version not found for this article.")
        return version

    def latest(self, project_id: int) -> PromptVersion | None:
        return self.db.scalar(
            select(PromptVersion)
            .where(PromptVersion.project_id == project_id)
            .order_by(PromptVersion.version_no.desc(), PromptVersion.id.desc())
            .limit(1)
        )

    def latest_for_article(self, article_id: int) -> PromptVersion | None:
        return self.db.scalar(
            select(PromptVersion)
            .where(PromptVersion.article_id == article_id)
            .order_by(PromptVersion.version_no.desc(), PromptVersion.id.desc())
            .limit(1)
        )

    def approved(self, project_id: int) -> PromptVersion | None:
        article = self.db.scalar(
            select(Article).where(Article.project_id == project_id).order_by(Article.id.desc())
        )
        if article is not None:
            approved = self.approved_for_article(article.id)
            if approved is not None:
                return approved
        return self.db.scalar(
            select(PromptVersion)
            .where(
                PromptVersion.project_id == project_id,
                PromptVersion.status == PromptVersionStatus.APPROVED,
            )
            .order_by(PromptVersion.version_no.desc(), PromptVersion.id.desc())
            .limit(1)
        )

    def approved_for_article(self, article_id: int) -> PromptVersion | None:
        approved = self.db.scalar(
            select(PromptVersion)
            .where(
                PromptVersion.article_id == article_id,
                PromptVersion.status == PromptVersionStatus.APPROVED,
            )
            .order_by(PromptVersion.version_no.desc(), PromptVersion.id.desc())
            .limit(1)
        )
        if approved is not None:
            return approved
        # Legacy fallback: a project-level prompt approved before prompts were
        # scoped per article still applies until the article gets its own.
        article = self.db.get(Article, article_id)
        if article is None:
            return None
        return self.db.scalar(
            select(PromptVersion)
            .where(
                PromptVersion.project_id == article.project_id,
                PromptVersion.article_id.is_(None),
                PromptVersion.status == PromptVersionStatus.APPROVED,
            )
            .order_by(PromptVersion.version_no.desc(), PromptVersion.id.desc())
            .limit(1)
        )

    # ------------------------------------------------------------------ writes
    def _next_version_no(self, article_id: int) -> int:
        current = self.db.scalar(
            select(func.max(PromptVersion.version_no)).where(
                PromptVersion.article_id == article_id
            )
        )
        return int(current or 0) + 1

    def _demote_approved(self, article_id: int) -> None:
        self.db.execute(
            update(PromptVersion)
            .where(
                PromptVersion.article_id == article_id,
                PromptVersion.status == PromptVersionStatus.APPROVED,
            )
            .values(status=PromptVersionStatus.SUPERSEDED)
        )

    def _create_version(
        self,
        *,
        article: Article,
        project: Project,
        content: str,
        source: PromptVersionSource,
        parent_version_id: int | None,
        execution_id: int | None,
        safety_result: dict,
        analysis: dict,
        demote_approved: bool = True,
    ) -> PromptVersion:
        if demote_approved:
            self._demote_approved(article.id)
        version = PromptVersion(
            project_id=project.id,
            article_id=article.id,
            version_no=self._next_version_no(article.id),
            content=content,
            source=source,
            status=PromptVersionStatus.DRAFT,
            parent_version_id=parent_version_id,
            execution_id=execution_id,
            safety_result=safety_result,
            analysis=analysis,
        )
        self.db.add(version)
        project.status = ProjectStatus.PROMPT_GENERATED
        project.last_activity_at = datetime.now(UTC)
        self.db.flush()
        return version

    @staticmethod
    def _template(
        project: Project, article: Article, template_id: int | None, db: Session
    ) -> str:
        topic = article.topic or project.topic
        if template_id is not None:
            template = db.get(PromptTemplate, template_id)
            if template is None:
                raise NotFoundError("Prompt template not found.")
            try:
                return template.content.format(
                    content_type=project.content_type,
                    topic=topic,
                    technology_stack=project.technology_stack,
                    target_audience=project.target_audience,
                    context=project.context,
                    desired_length=project.desired_length,
                    technical_depth=project.technical_depth,
                    prerequisites=project.prerequisites,
                    final_deliverable=project.final_deliverable,
                )
            except (KeyError, IndexError) as exc:
                raise ConflictError("The prompt template contains unsupported placeholders.") from exc
        return render_default_prompt(project, topic=topic)

    def _generation_prompt(
        self,
        project: Project,
        article: Article,
        template_id: int | None,
        instructions: str,
    ) -> str:
        template = self._template(project, article, template_id, self.db)
        return f"""Create the initial article-writing prompt for one article in this series.

## Series / project details
Series: {project.topic}
Content type: {project.content_type}
Technology stack: {project.technology_stack}
Target audience: {project.target_audience}
Skill level: {project.skill_level}
Series context: {project.context}
Learning objectives: {project.learning_objectives}
Prerequisites: {project.prerequisites}
Desired length: {project.desired_length}
Technical depth: {project.technical_depth}
Writing style: {project.writing_style}
Final deliverable: {project.final_deliverable}

## This article
Topic: {article.topic or project.topic}
Brief: {article.brief or "None provided."}

## Starting template
{template}

## Additional instructions
{instructions or "None."}

Return the complete initial prompt for this article."""

    @staticmethod
    def _refinement_prompt(
        project: Project, article: Article, base: PromptVersion, instructions: str
    ) -> str:
        return f"""Revise the complete article-writing prompt below.

## Project context
Series: {project.topic}
Content type: {project.content_type}
Audience: {project.target_audience}
Desired length: {project.desired_length}
Technical depth: {project.technical_depth}
Final deliverable: {project.final_deliverable}

## Article context
Topic: {article.topic or project.topic}
Brief: {article.brief or "None provided."}

## Current prompt
{base.content}

## User's modification instructions
{instructions or "Improve clarity and completeness without changing the author's intent."}

Return only the complete revised prompt."""

    def _store_generated_prompt(
        self,
        *,
        article: Article,
        project: Project,
        raw_content: str,
        source: PromptVersionSource,
        parent_version_id: int | None,
        execution_id: int | None,
        safety_result: dict,
        analysis: dict,
        demote_approved: bool = True,
    ) -> PromptVersion:
        content = strip_outer_fence(raw_content)
        conflicts = detect_prompt_conflicts(
            f"{project.context}\n{project.learning_objectives}\n{project.prerequisites}\n{article.brief}\n{content}",
            project.technical_depth,
            project.target_audience,
        )
        version = self._create_version(
            article=article,
            project=project,
            content=content,
            source=source,
            parent_version_id=parent_version_id,
            execution_id=execution_id,
            safety_result=safety_result,
            analysis={**analysis, "conflicts": conflicts},
            demote_approved=demote_approved,
        )
        self.db.commit()
        self.db.refresh(version)
        return version

    async def generate(self, payload: PromptGenerateRequest) -> tuple[PromptVersion, int]:
        article = self.resolve_article(
            article_id=payload.article_id, project_id=payload.project_id
        )
        project = article.project
        prompt = self._generation_prompt(
            project, article, payload.template_id, payload.instructions
        )
        result = await AIOrchestrator(self.db).run(
            project=project,
            task_type=TaskType.PROMPT_GENERATION,
            prompt=prompt,
            article_id=article.id,
        )
        version = self._store_generated_prompt(
            article=article,
            project=project,
            raw_content=result.content,
            source=PromptVersionSource.GENERATED,
            parent_version_id=None,
            execution_id=result.execution.id,
            safety_result=result.safety.model_dump(mode="json"),
            analysis={"generated_from_template": payload.template_id},
            demote_approved=False,
        )
        return version, result.execution.id

    async def generate_stream(self, payload: PromptGenerateRequest) -> AsyncIterator[dict]:
        article = self.resolve_article(
            article_id=payload.article_id, project_id=payload.project_id
        )
        project = article.project
        prompt = self._generation_prompt(
            project, article, payload.template_id, payload.instructions
        )
        async for event in AIOrchestrator(self.db).stream(
            project=project,
            task_type=TaskType.PROMPT_GENERATION,
            prompt=prompt,
            article_id=article.id,
        ):
            if event["type"] == "delta":
                yield event
                continue
            result = event["result"]
            version = self._store_generated_prompt(
                article=article,
                project=project,
                raw_content=result.content,
                source=PromptVersionSource.GENERATED,
                parent_version_id=None,
                execution_id=result.execution.id,
                safety_result=result.safety.model_dump(mode="json"),
                analysis={"generated_from_template": payload.template_id},
                demote_approved=False,
            )
            yield {"type": "done", "version": version, "execution_id": result.execution.id}

    async def save(self, payload: PromptSaveRequest) -> PromptVersion:
        article = self.resolve_article(
            article_id=payload.article_id, project_id=payload.project_id
        )
        project = article.project
        safety = SafetyService(self.db)
        try:
            result, _event = await safety.enforce(
                payload.content,
                stage="prompt",
                project_id=project.id,
                article_id=article.id,
            )
        except SafetyViolation:
            self.db.commit()
            raise
        conflicts = detect_prompt_conflicts(
            f"{project.context}\n{project.learning_objectives}\n{project.prerequisites}\n{article.brief}\n{payload.content}",
            project.technical_depth,
            project.target_audience,
        )
        latest = self.latest_for_article(article.id)
        version = self._create_version(
            article=article,
            project=project,
            content=payload.content,
            source=payload.source,
            parent_version_id=latest.id if latest else None,
            execution_id=None,
            safety_result=result.model_dump(mode="json"),
            analysis={"conflicts": conflicts, "notes": payload.notes},
        )
        self.db.commit()
        self.db.refresh(version)
        return version

    async def refine(self, payload: PromptRefineRequest) -> tuple[PromptVersion, int]:
        article = self.resolve_article(
            article_id=payload.article_id, project_id=payload.project_id
        )
        project = article.project
        base = self.get_article_version(article.id, payload.base_version_id)
        prompt = self._refinement_prompt(project, article, base, payload.instructions)
        result = await AIOrchestrator(self.db).run(
            project=project,
            task_type=TaskType.PROMPT_REFINEMENT,
            prompt=prompt,
            article_id=article.id,
            prompt_version_id=base.id,
        )
        version = self._store_generated_prompt(
            article=article,
            project=project,
            raw_content=result.content,
            source=PromptVersionSource.REFINED,
            parent_version_id=base.id,
            execution_id=result.execution.id,
            safety_result=result.safety.model_dump(mode="json"),
            analysis={"refined_from": base.version_no},
        )
        return version, result.execution.id

    async def refine_stream(self, payload: PromptRefineRequest) -> AsyncIterator[dict]:
        article = self.resolve_article(
            article_id=payload.article_id, project_id=payload.project_id
        )
        project = article.project
        base = self.get_article_version(article.id, payload.base_version_id)
        prompt = self._refinement_prompt(project, article, base, payload.instructions)
        async for event in AIOrchestrator(self.db).stream(
            project=project,
            task_type=TaskType.PROMPT_REFINEMENT,
            prompt=prompt,
            article_id=article.id,
            prompt_version_id=base.id,
        ):
            if event["type"] == "delta":
                yield event
                continue
            result = event["result"]
            version = self._store_generated_prompt(
                article=article,
                project=project,
                raw_content=result.content,
                source=PromptVersionSource.REFINED,
                parent_version_id=base.id,
                execution_id=result.execution.id,
                safety_result=result.safety.model_dump(mode="json"),
                analysis={"refined_from": base.version_no},
            )
            yield {"type": "done", "version": version, "execution_id": result.execution.id}

    async def _restore_version(
        self, article: Article, project: Project, source: PromptVersion
    ) -> PromptVersion:
        safety = SafetyService(self.db)
        try:
            result, _event = await safety.enforce(
                source.content,
                stage="prompt",
                project_id=project.id,
                article_id=article.id,
            )
        except SafetyViolation:
            self.db.commit()
            raise
        latest = self.latest_for_article(article.id)
        version = self._create_version(
            article=article,
            project=project,
            content=source.content,
            source=PromptVersionSource.RESTORED,
            parent_version_id=latest.id if latest else source.id,
            execution_id=None,
            safety_result=result.model_dump(mode="json"),
            analysis={"restored_from": source.version_no, "conflicts": []},
        )
        self.db.commit()
        self.db.refresh(version)
        return version

    async def restore(self, project_id: int, version_id: int) -> PromptVersion:
        project = self.get_project(project_id)
        source = self.get_version(project_id, version_id)
        article = (
            self.get_article(source.article_id)
            if source.article_id is not None
            else self.resolve_article(project_id=project_id)
        )
        return await self._restore_version(article, project, source)

    async def restore_for_article(self, article_id: int, version_id: int) -> PromptVersion:
        article = self.get_article(article_id)
        source = self.get_article_version(article_id, version_id)
        return await self._restore_version(article, article.project, source)

    async def _approve_version(
        self, article: Article, project: Project, version: PromptVersion
    ) -> PromptVersion:
        safety = SafetyService(self.db)
        try:
            result, _event = await safety.enforce(
                version.content,
                stage="prompt",
                project_id=project.id,
                article_id=article.id,
                prompt_version_id=version.id,
            )
        except SafetyViolation:
            self.db.commit()
            raise
        self._demote_approved(article.id)
        version.status = PromptVersionStatus.APPROVED
        from app.models.base import utcnow

        version.approved_at = utcnow()
        version.safety_result = result.model_dump(mode="json")
        project.status = ProjectStatus.PROMPT_APPROVED
        project.last_activity_at = datetime.now(UTC)
        self.db.commit()
        self.db.refresh(version)
        return version

    async def approve(self, project_id: int, version_id: int) -> PromptVersion:
        project = self.get_project(project_id)
        version = self.get_version(project_id, version_id)
        article = (
            self.get_article(version.article_id)
            if version.article_id is not None
            else self.resolve_article(project_id=project_id)
        )
        return await self._approve_version(article, project, version)

    async def approve_for_article(self, article_id: int, version_id: int) -> PromptVersion:
        article = self.get_article(article_id)
        version = self.get_article_version(article_id, version_id)
        return await self._approve_version(article, article.project, version)

    def versions(self, project_id: int) -> list[PromptVersion]:
        self.get_project(project_id)
        return list(
            self.db.scalars(
                select(PromptVersion)
                .where(PromptVersion.project_id == project_id)
                .order_by(PromptVersion.version_no.desc(), PromptVersion.id.desc())
            )
        )

    def versions_for_article(self, article_id: int) -> list[PromptVersion]:
        self.get_article(article_id)
        return list(
            self.db.scalars(
                select(PromptVersion)
                .where(PromptVersion.article_id == article_id)
                .order_by(PromptVersion.version_no.desc(), PromptVersion.id.desc())
            )
        )

    def history(self, project_id: int) -> list[PromptVersion]:
        return self.versions(project_id)
