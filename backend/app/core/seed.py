from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.model_registry import DEFAULT_BASE_URLS
from app.models.ai import AIProvider
from app.models.enums import ProviderKind
from app.models.project import PromptTemplate
from app.safety.evaluations.runner import seed_eval_cases
from app.services.content_utils import DEFAULT_PROMPT_TEMPLATE

DEFAULT_PROVIDERS = (
    ("Ollama (Local)", ProviderKind.OLLAMA, True),
    ("OpenRouter", ProviderKind.OPENROUTER, False),
    ("Anthropic Claude", ProviderKind.ANTHROPIC, False),
    ("OpenAI", ProviderKind.OPENAI, False),
    ("Google Gemini", ProviderKind.GOOGLE, False),
)


def seed_defaults(db: Session) -> None:
    for name, kind, enabled in DEFAULT_PROVIDERS:
        existing = db.scalar(select(AIProvider).where(AIProvider.name == name))
        if existing is None:
            db.add(
                AIProvider(
                    name=name,
                    kind=kind,
                    base_url=DEFAULT_BASE_URLS[kind],
                    enabled=enabled,
                    is_default=kind is ProviderKind.OLLAMA,
                    capabilities={
                        "streaming": True,
                        "model_discovery": True,
                        "local": kind is ProviderKind.OLLAMA,
                        "direct_integration": kind is not ProviderKind.OPENROUTER,
                    },
                    notes="Local models. No API charge normally applies."
                    if kind is ProviderKind.OLLAMA
                    else "Add credentials in Settings and enable this provider.",
                )
            )

    template = db.scalar(
        select(PromptTemplate).where(PromptTemplate.name == "Default technical article prompt")
    )
    if template is None:
        db.add(
            PromptTemplate(
                name="Default technical article prompt",
                description="Structured starting point for technical articles and tutorials.",
                content=DEFAULT_PROMPT_TEMPLATE,
                is_default=True,
                is_builtin=True,
            )
        )
    db.commit()
    seed_eval_cases(db)
