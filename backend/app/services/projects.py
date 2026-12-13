from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.ai import GenerationExecution, TokenUsage
from app.models.content import ArticleReview
from app.models.enums import ProjectStatus, PromptVersionStatus
from app.models.project import Article, ArticleVersion, Project, ProjectSettings, PromptVersion
from app.safety.service import SafetyService
from app.schemas.articles import ArticleSummary
from app.schemas.projects import ProjectCreate, ProjectSettingsUpdate, ProjectSummary, ProjectUpdate
from app.services.errors import NotFoundError
from app.services.usage import UsageService


def _project_text(values: dict) -> str:
    mapping = [
        ("topic", "Topic"),
        ("content_type", "Content type"),
        ("technology_stack", "Technology stack"),
        ("target_audience", "Target audience"),
        ("skill_level", "Skill level"),
        ("context", "Context"),
        ("learning_objectives", "Learning objectives"),
        ("prerequisites", "Prerequisites"),
        ("desired_length", "Desired length"),
        ("technical_depth", "Technical depth"),
        ("writing_style", "Writing style"),
        ("final_deliverable", "Final deliverable"),
    ]
    return "\n".join(f"{label}: {values.get(key, '')}" for key, label in mapping)


class ProjectService:
    def __init__(self, db: Session) -> None:
        self.db = db

    async def create(self, payload: ProjectCreate) -> Project:
        values = payload.model_dump(exclude={"settings"})
        text = _project_text(values)
        safety = SafetyService(self.db)
        result, event = await safety.evaluate(text, stage="project_input")
        if result.decision.value != "allow":
            self.db.commit()
            from app.safety.guards import SafetyViolation

            raise SafetyViolation(result=result, event_id=event.id)

        project = Project(**values, safety_status=result.decision.value)
        settings_payload = payload.settings or ProjectSettingsUpdate()
        project.settings = ProjectSettings(**settings_payload.model_dump())
        self.db.add(project)
        self.db.flush()
        event.project_id = project.id
        self.db.commit()
        self.db.refresh(project)
        return project

    def get(self, project_id: int) -> Project:
        project = self.db.get(Project, project_id)
        if project is None:
            raise NotFoundError("Project not found.")
        return project

    async def update(self, project_id: int, payload: ProjectUpdate) -> Project:
        project = self.get(project_id)
        update_data = payload.model_dump(exclude_unset=True, exclude={"settings"})
        prospective = {
            "topic": project.topic,
            "content_type": project.content_type,
            "technology_stack": project.technology_stack,
            "target_audience": project.target_audience,
            "skill_level": project.skill_level,
            "context": project.context,
            "learning_objectives": project.learning_objectives,
            "prerequisites": project.prerequisites,
            "desired_length": project.desired_length,
            "technical_depth": project.technical_depth,
            "writing_style": project.writing_style,
            "final_deliverable": project.final_deliverable,
        }
        for key, value in update_data.items():
            if key in prospective and value is not None:
                prospective[key] = value
        safety = SafetyService(self.db)
        result, event = await safety.evaluate(
            _project_text(prospective), stage="project_input", project_id=project.id
        )
        if result.decision.value != "allow":
            self.db.commit()
            from app.safety.guards import SafetyViolation

            raise SafetyViolation(result=result, event_id=event.id)

        for key, value in update_data.items():
            if value is not None:
                setattr(project, key, value)
        if payload.settings is not None:
            if project.settings is None:
                project.settings = ProjectSettings(**payload.settings.model_dump())
            else:
                for key, value in payload.settings.model_dump().items():
                    setattr(project.settings, key, value)
        project.safety_status = result.decision.value
        project.last_activity_at = datetime.now(UTC)
        self.db.commit()
        self.db.refresh(project)
        return project

    def delete(self, project_id: int) -> None:
        project = self.get(project_id)
        self.db.delete(project)
        self.db.commit()

    def _summarize(self, project: Project) -> ProjectSummary:
        latest_prompt = self.db.scalar(
            select(PromptVersion)
            .where(PromptVersion.project_id == project.id)
            .order_by(PromptVersion.version_no.desc())
            .limit(1)
        )
        approved_prompt = self.db.scalar(
            select(PromptVersion)
            .where(
                PromptVersion.project_id == project.id,
                PromptVersion.status == PromptVersionStatus.APPROVED,
            )
            .order_by(PromptVersion.version_no.desc())
            .limit(1)
        )
        articles = list(
            self.db.scalars(
                select(Article).where(Article.project_id == project.id).order_by(Article.id)
            )
        )
        latest_article = articles[-1] if articles else None
        version_count = 0
        review_count = 0
        if articles:
            article_ids = [article.id for article in articles]
            version_count = int(
                self.db.scalar(
                    select(func.count(ArticleVersion.id)).where(
                        ArticleVersion.article_id.in_(article_ids)
                    )
                )
                or 0
            )
            review_count = int(
                self.db.scalar(
                    select(func.count(ArticleReview.id)).where(
                        ArticleReview.article_id.in_(article_ids)
                    )
                )
                or 0
            )
        finalized_count = sum(1 for article in articles if article.status == "finalized")
        execution_count = int(
            self.db.scalar(
                select(func.count(GenerationExecution.id)).where(
                    GenerationExecution.project_id == project.id
                )
            )
            or 0
        )
        input_total = self.db.scalar(
            select(func.sum(TokenUsage.input_tokens))
            .join(GenerationExecution, TokenUsage.execution_id == GenerationExecution.id)
            .where(GenerationExecution.project_id == project.id)
        )
        output_total = self.db.scalar(
            select(func.sum(TokenUsage.output_tokens))
            .join(GenerationExecution, TokenUsage.execution_id == GenerationExecution.id)
            .where(GenerationExecution.project_id == project.id)
        )
        total_tokens = (
            int(input_total or 0) + int(output_total or 0)
            if input_total is not None or output_total is not None
            else None
        )
        return ProjectSummary(
            **{
                **project.__dict__,
                "settings": project.settings,
                "latest_prompt_version": latest_prompt.version_no if latest_prompt else None,
                "approved_prompt_version": approved_prompt.version_no if approved_prompt else None,
                "article_id": latest_article.id if latest_article else None,
                "article_title": latest_article.title if latest_article else None,
                "article_version_count": version_count,
                "article_count": len(articles),
                "finalized_article_count": finalized_count,
                "articles": [ArticleSummary.model_validate(article) for article in articles],
                "review_count": review_count,
                "execution_count": execution_count,
                "total_tokens": total_tokens,
            }
        )

    def summary(self, project_id: int) -> ProjectSummary:
        return self._summarize(self.get(project_id))

    def list(
        self,
        *,
        query: str | None,
        status: ProjectStatus | None,
        limit: int,
        offset: int,
    ) -> tuple[list[ProjectSummary], int]:
        statement = select(Project)
        count_statement = select(func.count(Project.id))
        if query:
            pattern = f"%{query}%"
            condition = or_(Project.topic.ilike(pattern), Project.context.ilike(pattern))
            statement = statement.where(condition)
            count_statement = count_statement.where(condition)
        if status:
            statement = statement.where(Project.status == status)
            count_statement = count_statement.where(Project.status == status)
        total = int(self.db.scalar(count_statement) or 0)
        projects = list(
            self.db.scalars(
                statement.order_by(Project.last_activity_at.desc()).offset(offset).limit(limit)
            )
        )
        return [self._summarize(project) for project in projects], total

    def article_usage(self, project_id: int):
        self.get(project_id)
        article = self.db.scalar(
            select(Article).where(Article.project_id == project_id).order_by(Article.id.desc())
        )
        if article is None:
            raise NotFoundError("This project does not have an article yet.")
        return UsageService(self.db).article_usage(article.id)
