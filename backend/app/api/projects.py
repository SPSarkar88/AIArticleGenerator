from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.enums import ProjectStatus
from app.schemas.projects import (
    ProjectCreate,
    ProjectList,
    ProjectRead,
    ProjectSummary,
    ProjectUpdate,
)
from app.schemas.usage import ArticleUsage, UsageSummary
from app.services.projects import ProjectService
from app.services.usage import UsageService

router = APIRouter(tags=["projects"])


@router.post("/projects", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    return await ProjectService(db).create(payload)


@router.get("/projects", response_model=ProjectList)
def list_projects(
    q: str | None = None,
    project_status: ProjectStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    items, total = ProjectService(db).list(
        query=q, status=project_status, limit=limit, offset=offset
    )
    return ProjectList(items=items, total=total, limit=limit, offset=offset)


@router.get("/projects/{project_id}", response_model=ProjectSummary)
def get_project(project_id: int, db: Session = Depends(get_db)):
    return ProjectService(db).summary(project_id)


@router.put("/projects/{project_id}", response_model=ProjectSummary)
async def update_project(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db)):
    service = ProjectService(db)
    await service.update(project_id, payload)
    return service.summary(project_id)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, db: Session = Depends(get_db)):
    ProjectService(db).delete(project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/projects/{project_id}/usage", response_model=UsageSummary)
def project_usage(project_id: int, db: Session = Depends(get_db)):
    ProjectService(db).get(project_id)
    return UsageService(db).summary(project_id=project_id)


@router.get("/projects/{project_id}/article-usage", response_model=ArticleUsage)
def project_article_usage(project_id: int, db: Session = Depends(get_db)):
    return ProjectService(db).article_usage(project_id)
