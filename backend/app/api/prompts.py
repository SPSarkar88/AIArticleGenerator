from __future__ import annotations

import asyncio
import difflib

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.streaming import SSE_HEADERS, sse_event, stream_error_payload
from app.core.database import SessionLocal, get_db
from app.models.project import PromptTemplate
from app.schemas.prompts import (
    PromptApproveRequest,
    PromptCompareResponse,
    PromptGenerateRequest,
    PromptGenerateResponse,
    PromptRefineRequest,
    PromptSaveRequest,
    PromptTemplateRead,
    PromptVersionRead,
    PromptVersionSummary,
)
from app.services.prompts import PromptService

router = APIRouter(prefix="/prompts", tags=["prompts"])


@router.get("/templates", response_model=list[PromptTemplateRead])
def list_templates(db: Session = Depends(get_db)):
    return list(
        db.scalars(select(PromptTemplate).order_by(PromptTemplate.is_default.desc(), PromptTemplate.name))
    )


@router.post("/generate", response_model=PromptGenerateResponse)
async def generate_prompt(payload: PromptGenerateRequest, db: Session = Depends(get_db)):
    prompt, execution_id = await PromptService(db).generate(payload)
    return PromptGenerateResponse(prompt=PromptVersionRead.model_validate(prompt), execution_id=execution_id)


@router.post("/generate/stream")
async def generate_prompt_stream(payload: PromptGenerateRequest):
    """SSE variant of prompt generation that streams moderated text deltas."""

    async def event_stream():
        db = SessionLocal()
        try:
            async for item in PromptService(db).generate_stream(payload):
                if item["type"] == "delta":
                    yield sse_event("delta", {"text": item["text"]})
                    continue
                prompt = PromptVersionRead.model_validate(item["version"]).model_dump(mode="json")
                yield sse_event(
                    "done", {"prompt": prompt, "execution_id": item["execution_id"]}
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


@router.post("/refine", response_model=PromptGenerateResponse)
async def refine_prompt(payload: PromptRefineRequest, db: Session = Depends(get_db)):
    prompt, execution_id = await PromptService(db).refine(payload)
    return PromptGenerateResponse(prompt=PromptVersionRead.model_validate(prompt), execution_id=execution_id)


@router.post("/refine/stream")
async def refine_prompt_stream(payload: PromptRefineRequest):
    """SSE variant of prompt refinement that streams moderated text deltas."""

    async def event_stream():
        db = SessionLocal()
        try:
            async for item in PromptService(db).refine_stream(payload):
                if item["type"] == "delta":
                    yield sse_event("delta", {"text": item["text"]})
                    continue
                prompt = PromptVersionRead.model_validate(item["version"]).model_dump(mode="json")
                yield sse_event(
                    "done", {"prompt": prompt, "execution_id": item["execution_id"]}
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


@router.post("/save", response_model=PromptVersionRead)
async def save_prompt(payload: PromptSaveRequest, db: Session = Depends(get_db)):
    return await PromptService(db).save(payload)


@router.get("/{project_id}/versions", response_model=list[PromptVersionSummary])
def list_versions(project_id: int, db: Session = Depends(get_db)):
    versions = PromptService(db).versions(project_id)
    return [_summarize(version) for version in versions]


@router.get("/by-article/{article_id}/versions", response_model=list[PromptVersionSummary])
def list_article_versions(article_id: int, db: Session = Depends(get_db)):
    versions = PromptService(db).versions_for_article(article_id)
    return [_summarize(version) for version in versions]


def _summarize(version) -> PromptVersionSummary:  # noqa: ANN001
    return PromptVersionSummary(
        id=version.id,
        project_id=version.project_id,
        article_id=version.article_id,
        version_no=version.version_no,
        source=version.source,
        status=version.status,
        parent_version_id=version.parent_version_id,
        execution_id=version.execution_id,
        safety_result=version.safety_result,
        analysis=version.analysis,
        approved_at=version.approved_at,
        created_at=version.created_at,
        content_preview=version.content[:280],
    )


@router.get("/by-article/{article_id}/versions/{version_id}", response_model=PromptVersionRead)
def get_article_version(article_id: int, version_id: int, db: Session = Depends(get_db)):
    return PromptService(db).get_article_version(article_id, version_id)


@router.post(
    "/by-article/{article_id}/versions/{version_id}/restore",
    response_model=PromptVersionRead,
)
async def restore_article_version(
    article_id: int, version_id: int, db: Session = Depends(get_db)
):
    return await PromptService(db).restore_for_article(article_id, version_id)


@router.post("/by-article/{article_id}/approve", response_model=PromptVersionRead)
async def approve_article_prompt(
    article_id: int, payload: PromptApproveRequest, db: Session = Depends(get_db)
):
    return await PromptService(db).approve_for_article(article_id, payload.version_id)


@router.get("/by-article/{article_id}/compare", response_model=PromptCompareResponse)
def compare_article_versions(
    article_id: int,
    left: int,
    right: int,
    db: Session = Depends(get_db),
):
    service = PromptService(db)
    left_version = service.get_article_version(article_id, left)
    right_version = service.get_article_version(article_id, right)
    diff = list(
        difflib.unified_diff(
            left_version.content.splitlines(),
            right_version.content.splitlines(),
            lineterm="",
        )
    )
    changed = sum(1 for line in diff if line.startswith(("+", "-")) and not line.startswith(("+++", "---")))
    return PromptCompareResponse(
        left=PromptVersionRead.model_validate(left_version),
        right=PromptVersionRead.model_validate(right_version),
        changed_lines=changed,
    )


@router.get("/{project_id}/versions/{version_id}", response_model=PromptVersionRead)
def get_version(project_id: int, version_id: int, db: Session = Depends(get_db)):
    return PromptService(db).get_version(project_id, version_id)


@router.post("/{project_id}/versions/{version_id}/restore", response_model=PromptVersionRead)
async def restore_version(project_id: int, version_id: int, db: Session = Depends(get_db)):
    return await PromptService(db).restore(project_id, version_id)


@router.post("/{project_id}/approve", response_model=PromptVersionRead)
async def approve_prompt(project_id: int, payload: PromptApproveRequest, db: Session = Depends(get_db)):
    version_id = payload.version_id
    return await PromptService(db).approve(project_id, version_id)


@router.get("/{project_id}/compare", response_model=PromptCompareResponse)
def compare_versions(
    project_id: int,
    left: int,
    right: int,
    db: Session = Depends(get_db),
):
    service = PromptService(db)
    left_version = service.get_version(project_id, left)
    right_version = service.get_version(project_id, right)
    diff = list(
        difflib.unified_diff(
            left_version.content.splitlines(),
            right_version.content.splitlines(),
            lineterm="",
        )
    )
    changed = sum(1 for line in diff if line.startswith(("+", "-")) and not line.startswith(("+++", "---")))
    return PromptCompareResponse(
        left=PromptVersionRead.model_validate(left_version),
        right=PromptVersionRead.model_validate(right_version),
        changed_lines=changed,
    )
