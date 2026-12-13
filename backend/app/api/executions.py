from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import SessionLocal, get_db
from app.models.ai import GenerationExecution
from app.schemas.common import ExecutionRead
from app.services.usage import UsageService

router = APIRouter(prefix="/executions", tags=["executions"])


def _execution_read(execution: GenerationExecution) -> ExecutionRead:
    return ExecutionRead(
        id=execution.id,
        project_id=execution.project_id,
        article_id=execution.article_id,
        article_version_id=execution.article_version_id,
        prompt_version_id=execution.prompt_version_id,
        task_type=execution.task_type,
        provider=execution.provider,
        model_identifier=execution.model_identifier,
        status=execution.status,
        finish_reason=execution.finish_reason,
        trace_id=execution.trace_id,
        input_char_count=execution.input_char_count,
        output_char_count=execution.output_char_count,
        error_code=execution.error_code,
        error_message=execution.error_message,
        started_at=execution.started_at,
        completed_at=execution.completed_at,
        created_at=execution.created_at,
        usage=UsageService.execution_usage_dict(execution),
    )


@router.get("", response_model=list[ExecutionRead])
def list_executions(
    project_id: int | None = None,
    task_type: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    statement = (
        select(GenerationExecution)
        .options(selectinload(GenerationExecution.usage))
        .order_by(GenerationExecution.created_at.desc())
        .limit(limit)
    )
    if project_id is not None:
        statement = statement.where(GenerationExecution.project_id == project_id)
    if task_type:
        statement = statement.where(GenerationExecution.task_type == task_type)
    return [_execution_read(execution) for execution in db.scalars(statement)]


@router.get("/{execution_id}", response_model=ExecutionRead)
def get_execution(execution_id: int, db: Session = Depends(get_db)):
    execution = db.get(GenerationExecution, execution_id)
    if execution is None:
        raise HTTPException(status_code=404, detail="Execution not found.")
    return _execution_read(execution)


@router.get("/{execution_id}/events")
async def execution_events(execution_id: int):
    """SSE status channel. Completed results live in the execution record."""
    db = SessionLocal()
    try:
        execution = db.get(GenerationExecution, execution_id)
        if execution is None:
            raise HTTPException(status_code=404, detail="Execution not found.")
    finally:
        db.close()

    async def event_stream():
        terminal = {"success", "failed", "cancelled"}
        last_status: str | None = None
        idle_ticks = 0
        while True:
            db = SessionLocal()
            try:
                execution = db.get(GenerationExecution, execution_id)
                if execution is None:
                    yield "event: error\ndata: {\"message\":\"Execution not found\"}\n\n"
                    return
                payload = {
                    "execution_id": execution.id,
                    "status": execution.status,
                    "trace_id": execution.trace_id,
                    "task_type": execution.task_type,
                    "error_code": execution.error_code,
                    "completed_at": execution.completed_at.isoformat()
                    if execution.completed_at
                    else None,
                    "usage": UsageService.execution_usage_dict(execution),
                }
                if payload["status"] != last_status:
                    yield f"event: status\ndata: {json.dumps(payload)}\n\n"
                    last_status = payload["status"]
                if execution.status in terminal:
                    yield "event: done\ndata: {}\n\n"
                    return
            finally:
                db.close()
            idle_ticks += 1
            if idle_ticks % 30 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
