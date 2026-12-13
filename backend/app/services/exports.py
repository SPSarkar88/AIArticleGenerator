from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.project import Article
from app.safety.service import SafetyService
from app.services.content_utils import slugify
from app.services.errors import ExportBlockedError, NotFoundError
from app.services.frontmatter import extract_frontmatter, strip_frontmatter


@dataclass(slots=True)
class ExportResult:
    filename: str
    content: str
    media_type: str
    is_draft: bool


class ExportService:
    def __init__(self, db: Session) -> None:
        self.db = db

    async def export_markdown(self, article_id: int) -> ExportResult:
        article = self.db.get(Article, article_id)
        if article is None:
            raise NotFoundError("Article not found.")
        project = article.project
        allow_draft = bool(project.settings and project.settings.allow_draft_export)
        safety = SafetyService(self.db)
        result, event, reasons = await safety.check_export(project, article, allow_draft)
        if result.decision.value != "allow" or reasons:
            self.db.commit()
            raise ExportBlockedError(
                "Export is blocked until the required safety and review checks pass.",
                details={
                    "reasons": reasons,
                    "safety_event_id": event.id,
                    "safety_decision": result.decision.value,
                    "categories": result.categories,
                },
            )
        self.db.commit()
        content = article.content.rstrip() + "\n"
        frontmatter = extract_frontmatter(content)
        body = strip_frontmatter(content)
        if not body.lstrip().startswith("# "):
            body = f"# {article.title}\n\n{body.lstrip()}"
        if frontmatter:
            content = f"{frontmatter}\n\n{body.strip()}\n"
        else:
            content = f"{body.rstrip()}\n"
        suffix = "-draft" if article.status != "finalized" else ""
        filename = f"{slugify(article.title)}{suffix}.md"
        return ExportResult(
            filename=filename,
            content=content,
            media_type="text/markdown; charset=utf-8",
            is_draft=bool(suffix),
        )
