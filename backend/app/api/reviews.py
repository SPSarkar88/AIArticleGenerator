from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.streaming import SSE_HEADERS, sse_event, stream_error_payload
from app.core.database import SessionLocal, get_db
from app.models.content import ArticleReview
from app.models.project import Article
from app.schemas.articles import ArticleRead
from app.schemas.common import SafetyResultSchema
from app.schemas.reviews import (
    FindingsApplyRequest,
    FindingsApplyResponse,
    FindingUpdate,
    ReviewFindingRead,
    ReviewGenerateRequest,
    ReviewGenerateResponse,
    ReviewRead,
    ReviewRewriteRequest,
    ReviewRewriteResponse,
)
from app.services.reviews import ReviewService

router = APIRouter(tags=["reviews"])


@router.post("/reviews/generate", response_model=ReviewGenerateResponse)
async def generate_review(payload: ReviewGenerateRequest, db: Session = Depends(get_db)):
    review, execution_id, safety = await ReviewService(db).generate(payload)
    return ReviewGenerateResponse(
        review=ReviewRead.model_validate(review),
        execution_id=execution_id,
        safety=SafetyResultSchema.model_validate(safety),
    )


@router.post("/reviews/generate/stream")
async def generate_review_stream(payload: ReviewGenerateRequest):
    """SSE variant of review generation that streams moderated JSON deltas."""

    async def event_stream():
        db = SessionLocal()
        try:
            async for item in ReviewService(db).generate_stream(payload):
                if item["type"] == "delta":
                    yield sse_event("delta", {"text": item["text"]})
                    continue
                if item["type"] == "stage":
                    yield sse_event(
                        "stage",
                        {"stage": item["stage"], "message": item.get("message", "")},
                    )
                    continue
                review = ReviewRead.model_validate(item["review"]).model_dump(mode="json")
                yield sse_event(
                    "done",
                    {
                        "review": review,
                        "execution_id": item["execution_id"],
                        "safety": item["safety"],
                    },
                )
        except asyncio.CancelledError:
            db.rollback()
            raise
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            yield sse_event("error", stream_error_payload(exc))
        finally:
            db.close()

    return StreamingResponse(
        event_stream(), media_type="text/event-stream", headers=SSE_HEADERS
    )


@router.get("/reviews/{review_id}", response_model=ReviewRead)
def get_review(review_id: int, db: Session = Depends(get_db)):
    return ReviewService(db).get(review_id)


@router.get("/articles/{article_id}/reviews", response_model=list[ReviewRead])
def list_reviews(article_id: int, db: Session = Depends(get_db)):
    return ReviewService(db).for_article(article_id)


@router.get("/projects/{project_id}/reviews", response_model=list[ReviewRead])
def list_project_reviews(project_id: int, db: Session = Depends(get_db)):
    article_ids = list(
        db.scalars(select(Article.id).where(Article.project_id == project_id))
    )
    if not article_ids:
        return []
    return list(
        db.scalars(
            select(ArticleReview)
            .where(ArticleReview.article_id.in_(article_ids))
            .order_by(ArticleReview.created_at.desc())
        )
    )


@router.patch("/reviews/{review_id}/findings/{finding_id}", response_model=ReviewFindingRead)
def update_finding(
    review_id: int,
    finding_id: int,
    payload: FindingUpdate,
    db: Session = Depends(get_db),
):
    return ReviewService(db).update_finding(
        review_id,
        finding_id,
        status=payload.status,
        edited_correction=payload.edited_correction,
    )


@router.post("/reviews/{review_id}/apply", response_model=FindingsApplyResponse)
async def apply_findings(
    review_id: int,
    payload: FindingsApplyRequest,
    db: Session = Depends(get_db),
):
    _review, article = await ReviewService(db).apply(
        review_id,
        payload.finding_ids,
        payload.corrections,
        payload.version_note,
    )

    return FindingsApplyResponse(
        article_version_id=article.current_version_id or 0,
        article=ArticleRead.model_validate(article),
    )


@router.post("/reviews/{review_id}/rewrite", response_model=ReviewRewriteResponse)
async def rewrite_from_review(
    review_id: int,
    payload: ReviewRewriteRequest,
    db: Session = Depends(get_db),
):
    _review, article, execution_id, safety, applied_finding_ids = await ReviewService(db).rewrite(
        review_id,
        finding_ids=payload.finding_ids,
        corrections=payload.corrections,
        instructions=payload.instructions,
        include_recommendations=payload.include_recommendations,
        version_note=payload.version_note,
    )
    return ReviewRewriteResponse(
        article_version_id=article.current_version_id or 0,
        article=ArticleRead.model_validate(article),
        execution_id=execution_id,
        safety=SafetyResultSchema.model_validate(safety),
        applied_finding_ids=applied_finding_ids,
    )
