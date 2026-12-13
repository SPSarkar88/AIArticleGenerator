from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from app.api.streaming import SSE_HEADERS, sse_event, stream_error_payload
from app.core.database import SessionLocal, get_db
from app.models.project import ArticleVersion
from app.schemas.articles import (
    ArticleCreateRequest,
    ArticleGenerateRequest,
    ArticleGenerateResponse,
    ArticleList,
    ArticleRead,
    ArticleRestoreRequest,
    ArticleSummary,
    ArticleUpdateRequest,
    ArticleVersionList,
    ArticleVersionRead,
    ArticleVersionSummary,
    OutlineGenerateRequest,
    OutlineGenerateResponse,
    SectionRegenerateRequest,
)
from app.schemas.common import SafetyResultSchema
from app.schemas.research import MetadataGenerateRequest, MetadataResponse
from app.schemas.usage import ArticleUsage
from app.services.articles import ArticleService
from app.services.metadata import MetadataService
from app.services.usage import UsageService

router = APIRouter(prefix="/articles", tags=["articles"])


@router.post("/outline", response_model=OutlineGenerateResponse)
async def generate_outline(payload: OutlineGenerateRequest, db: Session = Depends(get_db)):
    article, execution_id = await ArticleService(db).generate_outline(
        payload.project_id, payload.instructions, article_id=payload.article_id
    )
    return OutlineGenerateResponse(
        article=ArticleRead.model_validate(article), execution_id=execution_id
    )


@router.post("/generate", response_model=ArticleGenerateResponse)
async def generate_article(payload: ArticleGenerateRequest, db: Session = Depends(get_db)):
    article, execution_id, safety = await ArticleService(db).generate(payload)
    return ArticleGenerateResponse(
        article=ArticleRead.model_validate(article),
        execution_id=execution_id,
        safety=SafetyResultSchema.model_validate(safety),
    )


@router.post("/generate/stream")
async def generate_article_stream(payload: ArticleGenerateRequest):
    """SSE variant of full article generation that streams moderated text deltas."""

    async def event_stream():
        db = SessionLocal()
        try:
            async for item in ArticleService(db).generate_stream(payload):
                if item["type"] == "delta":
                    yield sse_event("delta", {"text": item["text"]})
                    continue
                if item["type"] == "stage":
                    yield sse_event(
                        "stage",
                        {"stage": item["stage"], "message": item.get("message", "")},
                    )
                    continue
                if item["type"] == "reset":
                    yield sse_event("reset", {"keep_chars": item.get("keep_chars", 0)})
                    continue
                article = ArticleRead.model_validate(item["article"]).model_dump(mode="json")
                yield sse_event(
                    "done",
                    {
                        "article": article,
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


@router.get("/by-project/{project_id}", response_model=ArticleRead)
def get_project_article(project_id: int, db: Session = Depends(get_db)):
    article = ArticleService(db).for_project(project_id)
    if article is None:
        raise HTTPException(status_code=404, detail="This project does not have an article yet.")
    return article


@router.get("/by-project/{project_id}/all", response_model=ArticleList)
def list_project_articles(project_id: int, db: Session = Depends(get_db)):
    articles = ArticleService(db).list_for_project(project_id)
    return ArticleList(
        items=[ArticleSummary.model_validate(article) for article in articles],
        total=len(articles),
    )


@router.post("/by-project/{project_id}", response_model=ArticleRead)
def create_project_article(
    project_id: int, payload: ArticleCreateRequest, db: Session = Depends(get_db)
):
    return ArticleService(db).create_for_project(project_id, payload)


@router.delete("/{article_id}", status_code=204)
def delete_article(article_id: int, db: Session = Depends(get_db)):
    ArticleService(db).delete(article_id)
    return Response(status_code=204)


@router.get("/{article_id}", response_model=ArticleRead)
def get_article(article_id: int, db: Session = Depends(get_db)):
    return ArticleService(db).get(article_id)


@router.put("/{article_id}", response_model=ArticleRead)
async def update_article(article_id: int, payload: ArticleUpdateRequest, db: Session = Depends(get_db)):
    return await ArticleService(db).update(article_id, payload)


@router.post("/{article_id}/regenerate", response_model=ArticleGenerateResponse)
async def regenerate_section(
    article_id: int, payload: SectionRegenerateRequest, db: Session = Depends(get_db)
):
    article, execution_id, safety = await ArticleService(db).regenerate_section(article_id, payload)
    return ArticleGenerateResponse(
        article=ArticleRead.model_validate(article),
        execution_id=execution_id,
        safety=SafetyResultSchema.model_validate(safety),
    )


@router.get("/{article_id}/versions", response_model=ArticleVersionList)
def list_versions(article_id: int, db: Session = Depends(get_db)):
    service = ArticleService(db)
    summaries = service.version_summaries(article_id)
    return ArticleVersionList(
        items=[ArticleVersionSummary.model_validate(item) for item in summaries],
        total=len(summaries),
    )


@router.get("/{article_id}/versions/{version_id}", response_model=ArticleVersionRead)
def get_version(article_id: int, version_id: int, db: Session = Depends(get_db)):
    article = ArticleService(db).get(article_id)
    version = db.get(ArticleVersion, version_id)
    if version is None or version.article_id != article.id:
        raise HTTPException(status_code=404, detail="Article version not found.")
    return version


@router.post("/{article_id}/restore", response_model=ArticleRead)
async def restore_version(article_id: int, payload: ArticleRestoreRequest, db: Session = Depends(get_db)):
    return await ArticleService(db).restore(article_id, payload.version_id)


@router.post("/{article_id}/finalize", response_model=ArticleRead)
async def finalize_article(article_id: int, db: Session = Depends(get_db)):
    return await ArticleService(db).finalize(article_id)


@router.get("/{article_id}/usage", response_model=ArticleUsage)
def article_usage(article_id: int, db: Session = Depends(get_db)):
    ArticleService(db).get(article_id)
    return UsageService(db).article_usage(article_id)


@router.post("/{article_id}/metadata", response_model=MetadataResponse)
async def generate_metadata(
    article_id: int, payload: MetadataGenerateRequest, db: Session = Depends(get_db)
):
    _article, metadata, execution_id, safety = await MetadataService(db).generate(
        article_id, instructions=payload.instructions
    )
    return MetadataResponse(
        article_id=article_id,
        metadata=metadata,
        execution_id=execution_id,
        safety=SafetyResultSchema.model_validate(safety),
    )
