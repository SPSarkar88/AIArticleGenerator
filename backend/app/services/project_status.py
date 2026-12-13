from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import ProjectStatus, PromptVersionStatus
from app.models.project import Article, Project, PromptVersion

FINALIZED = "finalized"


def refresh_project_status(db: Session, project: Project) -> ProjectStatus:
    """Roll a series' status up from its articles.

    Finalization is per article. The project only becomes FINALIZED when every
    article is finalized. Otherwise it reflects the furthest work in progress so
    the dashboard and filters remain meaningful.
    """

    articles = list(
        db.scalars(
            select(Article).where(Article.project_id == project.id).order_by(Article.id)
        )
    )
    if not articles:
        if project.status is ProjectStatus.SAFETY_CHECK_FAILED:
            return project.status
        if project.status is ProjectStatus.PROMPT_APPROVED:
            return project.status
        return project.status

    statuses = {article.status for article in articles}
    if statuses == {FINALIZED}:
        project.status = ProjectStatus.FINALIZED
    elif FINALIZED in statuses:
        # Some articles are done, others still in progress.
        project.status = ProjectStatus.EDITING
    elif statuses & {"reviewed", "review_completed"}:
        project.status = ProjectStatus.REVIEW_COMPLETED
    elif statuses & {"generated", "editing", "outline"}:
        project.status = ProjectStatus.EDITING
    elif statuses & {"reviewing", "review_pending"}:
        project.status = ProjectStatus.REVIEW_PENDING
    else:
        approved = db.scalar(
            select(PromptVersion.id).where(
                PromptVersion.project_id == project.id,
                PromptVersion.status == PromptVersionStatus.APPROVED,
            )
        )
        project.status = (
            ProjectStatus.PROMPT_APPROVED if approved else ProjectStatus.DRAFT
        )
    return project.status
