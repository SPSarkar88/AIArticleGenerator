from __future__ import annotations

from fastapi import APIRouter

from app.api import (
    articles,
    executions,
    exports,
    projects,
    prompts,
    providers,
    research,
    reviews,
    safety,
    usage,
)

api_router = APIRouter()
api_router.include_router(projects.router)
api_router.include_router(prompts.router)
api_router.include_router(articles.router)
api_router.include_router(reviews.router)
api_router.include_router(research.router)
api_router.include_router(providers.router)
api_router.include_router(usage.router)
api_router.include_router(safety.router)
api_router.include_router(executions.router)
api_router.include_router(exports.router)
