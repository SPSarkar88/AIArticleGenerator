from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

import app.models  # noqa: F401 - register SQLAlchemy metadata
from app.ai.model_registry import ProviderConfigurationError
from app.ai.orchestrator import DuplicateExecutionError
from app.ai.providers.base import ProviderError
from app.api.router import api_router
from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.core.schema_upgrade import ensure_schema
from app.core.seed import seed_defaults
from app.models.base import Base
from app.models.enums import SafetyDecision
from app.safety.guards import SafetyViolation
from app.services.errors import ServiceError

settings = get_settings()
logger = logging.getLogger("editorial")
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.auto_create_db:
        Base.metadata.create_all(bind=engine)
        ensure_schema(engine)
        with SessionLocal() as db:
            seed_defaults(db)
    logger.info("AI Editorial Workspace started")
    yield
    logger.info("AI Editorial Workspace stopped")


app = FastAPI(
    title=settings.app_name,
    version="1.2.0",
    description="Multi-model AI editorial workspace with mandatory safety controls and usage traceability.",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "X-Export-Draft", "Content-Disposition"],
)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex}"
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(SafetyViolation)
async def safety_violation_handler(_request: Request, exc: SafetyViolation):
    return JSONResponse(
        status_code=422,
        content={
            "error": "safety_policy",
            "decision": exc.result.decision.value,
            "message": exc.public_message,
            "categories": exc.result.categories,
            "reason": exc.result.reason,
            "confidence": exc.result.confidence,
            "policy_version": exc.result.policy_version,
            "event_id": exc.event_id,
            "manual_review_required": exc.result.manual_review_required,
        },
    )


@app.exception_handler(ServiceError)
async def service_error_handler(_request: Request, exc: ServiceError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.code, "message": str(exc), **exc.details},
    )


@app.exception_handler(ProviderConfigurationError)
async def provider_config_handler(_request: Request, exc: ProviderConfigurationError):
    return JSONResponse(
        status_code=409,
        content={"error": "provider_not_configured", "message": str(exc)},
    )


@app.exception_handler(ProviderError)
async def provider_error_handler(_request: Request, exc: ProviderError):
    return JSONResponse(
        status_code=502,
        content={"error": exc.code, "message": str(exc), "retryable": exc.retryable},
    )


@app.exception_handler(DuplicateExecutionError)
async def duplicate_handler(_request: Request, exc: DuplicateExecutionError):
    return JSONResponse(
        status_code=409,
        content={"error": "duplicate_execution", "message": str(exc)},
    )


@app.exception_handler(IntegrityError)
async def integrity_handler(_request: Request, exc: IntegrityError):
    logger.warning("Database integrity error: %s", exc)
    return JSONResponse(
        status_code=409,
        content={"error": "integrity_error", "message": "The change conflicts with existing data."},
    )


@app.exception_handler(RequestValidationError)
async def validation_handler(_request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"error": "invalid_request", "details": exc.errors()})


@app.get("/health", tags=["system"], include_in_schema=False)
@app.get("/api/health", tags=["system"])
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": "1.2.0",
        "safety_policy": "enabled",
        "policy_decisions": [decision.value for decision in SafetyDecision],
    }


app.include_router(api_router, prefix="/api")
