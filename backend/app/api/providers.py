from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.enums import TaskType
from app.schemas.providers import (
    ModelDiscoverRequest,
    ModelRead,
    ProviderCreate,
    ProviderRead,
    ProviderTestRequest,
    ProviderTestResult,
    ProviderUpdate,
    TaskModelConfigRead,
    TaskModelConfigUpsert,
)
from app.services.providers import ProviderService

router = APIRouter(tags=["providers"])


@router.get("/providers", response_model=list[ProviderRead])
def list_providers(db: Session = Depends(get_db)):
    return ProviderService(db).list()


@router.post("/providers", response_model=ProviderRead, status_code=status.HTTP_201_CREATED)
def create_provider(payload: ProviderCreate, db: Session = Depends(get_db)):
    return ProviderService(db).create(payload)


@router.post("/providers/test", response_model=ProviderTestResult)
async def test_provider(payload: ProviderTestRequest, db: Session = Depends(get_db)):
    return await ProviderService(db).test_connection(payload)


@router.put("/providers/{provider_id}", response_model=ProviderRead)
def update_provider(provider_id: int, payload: ProviderUpdate, db: Session = Depends(get_db)):
    return ProviderService(db).update(provider_id, payload)


@router.delete("/providers/{provider_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_provider(provider_id: int, db: Session = Depends(get_db)):
    ProviderService(db).delete(provider_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/models", response_model=list[ModelRead])
def list_models(provider_id: int | None = None, db: Session = Depends(get_db)):
    return ProviderService(db).models(provider_id)


@router.post("/models/discover", response_model=list[ModelRead])
async def discover_models(payload: ModelDiscoverRequest, db: Session = Depends(get_db)):
    return await ProviderService(db).discover_models(payload.provider_id)


@router.get("/settings/task-models", response_model=list[TaskModelConfigRead])
def list_task_models(db: Session = Depends(get_db)):
    return ProviderService(db).task_configs()


@router.put("/settings/task-models", response_model=list[TaskModelConfigRead])
def update_task_models(payload: list[TaskModelConfigUpsert], db: Session = Depends(get_db)):
    service = ProviderService(db)
    for item in payload:
        service.upsert_task_config(item)
    return service.task_configs()


@router.post("/settings/task-models", response_model=TaskModelConfigRead)
def upsert_task_model(payload: TaskModelConfigUpsert, db: Session = Depends(get_db)):
    return ProviderService(db).upsert_task_config(payload)


@router.delete("/settings/task-models/{task_type}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task_model(task_type: TaskType, db: Session = Depends(get_db)):
    ProviderService(db).delete_task_config(task_type)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/settings/provider-defaults")
def provider_defaults():
    return ProviderService.provider_defaults()
