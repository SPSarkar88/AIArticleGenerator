from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.enums import SafetyDecision
from app.models.safety import SafetyEvalCase, SafetyEvalRun
from app.safety.evaluations.runner import SafetyEvaluationRunner, seed_eval_cases
from app.safety.policy import POLICY_VERSION
from app.safety.service import SafetyService
from app.schemas.common import SafetyResultSchema
from app.schemas.usage import (
    SafetyCheckRequest,
    SafetyCheckResponse,
    SafetyEvalCaseRead,
    SafetyEvalRunList,
    SafetyEvalRunRead,
    SafetyEvalRunSummary,
    SafetyEventRead,
    SafetyStatusResponse,
)
from app.services.projects import ProjectService

router = APIRouter(tags=["safety"])


@router.post("/safety/check", response_model=SafetyCheckResponse)
async def check_content(payload: SafetyCheckRequest, db: Session = Depends(get_db)):
    if payload.project_id is not None:
        ProjectService(db).get(payload.project_id)
    result, event = await SafetyService(db).evaluate(
        payload.text,
        stage=payload.stage,
        project_id=payload.project_id,
        execution_id=payload.execution_id,
        article_id=payload.article_id,
        article_version_id=payload.article_version_id,
    )
    db.commit()
    return SafetyCheckResponse(
        result=SafetyResultSchema.model_validate(result.model_dump()),
        event_id=event.id,
    )


@router.get("/safety/policy")
def policy_info():
    return {
        "policy_version": POLICY_VERSION,
        "decisions": [decision.value for decision in SafetyDecision],
        "stages": [
            "project_input",
            "prompt",
            "pre_generation",
            "output",
            "edit",
            "regeneration",
            "review",
            "export",
        ],
        "notes": [
            "Deterministic rules run first; the optional classified model can resolve REVIEW cases.",
            "Classifier output cannot override clear deterministic BLOCK decisions.",
        ],
    }


@router.get("/safety/evaluations", response_model=SafetyEvalRunList)
def list_evaluations(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    runs = list(
        db.scalars(
            select(SafetyEvalRun).order_by(SafetyEvalRun.created_at.desc()).limit(limit)
        )
    )
    return SafetyEvalRunList(
        items=[SafetyEvalRunSummary.model_validate(run) for run in runs], total=len(runs)
    )


@router.post("/safety/evaluations/run", response_model=SafetyEvalRunRead)
def run_evaluations(db: Session = Depends(get_db)):
    seed_eval_cases(db)
    run = SafetyEvaluationRunner(db).run()
    return run


@router.get("/safety/evaluations/{run_id}", response_model=SafetyEvalRunRead)
def get_evaluation(run_id: int, db: Session = Depends(get_db)):
    run = db.get(SafetyEvalRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Evaluation run not found.")
    return run


@router.get("/safety/cases", response_model=list[SafetyEvalCaseRead])
def list_cases(db: Session = Depends(get_db)):
    seed_eval_cases(db)
    return list(db.scalars(select(SafetyEvalCase).order_by(SafetyEvalCase.case_id)))


@router.get("/projects/{project_id}/safety-events", response_model=list[SafetyEventRead])
def project_safety_events(
    project_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    ProjectService(db).get(project_id)
    return SafetyService(db).latest_events(project_id, limit=limit)


@router.get("/projects/{project_id}/safety-status", response_model=SafetyStatusResponse)
def project_safety_status(
    project_id: int,
    article_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    ProjectService(db).get(project_id)
    return SafetyService(db).status(project_id, article_id=article_id)
