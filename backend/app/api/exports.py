from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.errors import ValidationError
from app.services.exports import ExportService

router = APIRouter(prefix="/exports", tags=["exports"])


@router.get("/{article_id}")
async def export_article(
    article_id: int,
    format: str = Query(default="md"),
    db: Session = Depends(get_db),
):
    if format.lower() not in {"md", "markdown"}:
        raise ValidationError("MVP export supports Markdown only (format=md).")
    result = await ExportService(db).export_markdown(article_id)
    disposition = f"attachment; filename*=UTF-8''{quote(result.filename)}"
    return Response(
        content=result.content,
        media_type=result.media_type,
        headers={
            "Content-Disposition": disposition,
            "X-Export-Draft": "true" if result.is_draft else "false",
        },
    )
