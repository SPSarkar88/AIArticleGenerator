from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.research import (
    ResearchSourceCreate,
    ResearchSourceRead,
    ResearchSynthesisRequest,
    ResearchSynthesisResponse,
)
from app.services.research import ResearchService

router = APIRouter(tags=["research"])


@router.get("/projects/{project_id}/research-sources", response_model=list[ResearchSourceRead])
def list_research_sources(project_id: int, db: Session = Depends(get_db)):
    return ResearchService(db).sources(project_id)


@router.post(
    "/projects/{project_id}/research-sources", response_model=ResearchSourceRead, status_code=201
)
async def add_research_source(
    project_id: int, payload: ResearchSourceCreate, db: Session = Depends(get_db)
):
    source, _safety = await ResearchService(db).add_source(project_id, payload)
    return source


@router.delete("/projects/{project_id}/research-sources/{source_id}", status_code=204)
def delete_research_source(project_id: int, source_id: int, db: Session = Depends(get_db)):
    ResearchService(db).delete_source(project_id, source_id)
    return Response(status_code=204)


@router.post(
    "/projects/{project_id}/research/synthesize", response_model=ResearchSynthesisResponse
)
async def synthesize_research(
    project_id: int, payload: ResearchSynthesisRequest | None = None, db: Session = Depends(get_db)
):
    payload = payload or ResearchSynthesisRequest()
    project, execution_id, safety, source_count = await ResearchService(db).synthesize(
        project_id,
        instructions=payload.instructions,
        source_ids=payload.source_ids,
    )
    return ResearchSynthesisResponse(
        project_id=project.id,
        summary=project.research_summary,
        source_count=source_count,
        execution_id=execution_id,
        safety=safety,
    )
