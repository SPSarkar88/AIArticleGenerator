from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.usage import UsageSummary
from app.services.usage import UsageService

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("/summary", response_model=UsageSummary)
def usage_summary(
    project_id: int | None = None,
    article_id: int | None = None,
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return UsageService(db).summary(
        project_id=project_id,
        article_id=article_id,
        date_from=date_from,
        date_to=date_to,
    )
