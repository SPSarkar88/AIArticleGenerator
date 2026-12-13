from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers.anthropic_provider import AnthropicProvider
from app.ai.providers.base import BaseAIProvider
from app.ai.providers.google_provider import GoogleProvider
from app.ai.providers.ollama_provider import OllamaProvider
from app.ai.providers.openai_provider import OpenAICompatibleProvider, OpenRouterProvider
from app.core.encryption import get_secret_store
from app.models.ai import AIProvider, TaskModelConfiguration
from app.models.enums import ProviderKind, TaskType


class ProviderConfigurationError(RuntimeError):
    pass


PROVIDER_CLASSES: dict[ProviderKind, type[BaseAIProvider]] = {
    ProviderKind.OLLAMA: OllamaProvider,
    ProviderKind.OPENROUTER: OpenRouterProvider,
    ProviderKind.ANTHROPIC: AnthropicProvider,
    ProviderKind.OPENAI: OpenAICompatibleProvider,
    ProviderKind.GOOGLE: GoogleProvider,
}

DEFAULT_BASE_URLS: dict[ProviderKind, str] = {
    ProviderKind.OLLAMA: "http://localhost:11434",
    ProviderKind.OPENROUTER: "https://openrouter.ai/api/v1",
    ProviderKind.ANTHROPIC: "https://api.anthropic.com",
    ProviderKind.OPENAI: "https://api.openai.com/v1",
    ProviderKind.GOOGLE: "https://generativelanguage.googleapis.com",
}


class ModelRegistry:
    def __init__(self, db: Session) -> None:
        self.db = db

    def instantiate(
        self,
        provider: AIProvider,
        api_key_override: str | None = None,
        *,
        ignore_disabled: bool = False,
    ) -> BaseAIProvider:
        provider_class = PROVIDER_CLASSES.get(provider.kind)
        if provider_class is None:
            raise ProviderConfigurationError(f"Unsupported provider kind: {provider.kind}")
        if not provider.enabled and not ignore_disabled:
            raise ProviderConfigurationError(f"Provider '{provider.name}' is disabled.")
        api_key = api_key_override
        if api_key is None and provider.api_key_encrypted:
            api_key = get_secret_store().decrypt(provider.api_key_encrypted)
        extra_headers: dict[str, str] = {}
        if provider.kind is ProviderKind.OPENROUTER:
            extra_headers = {
                "HTTP-Referer": "http://localhost:5173",
                "X-Title": "AI Editorial Workspace",
            }
        return provider_class(
            base_url=provider.base_url,
            api_key=api_key,
            extra_headers=extra_headers,
        )

    def get_task_configuration(self, task_type: TaskType) -> TaskModelConfiguration:
        config = self.db.scalar(
            select(TaskModelConfiguration).where(TaskModelConfiguration.task_type == task_type)
        )
        if config is None:
            raise ProviderConfigurationError(
                f"No model is configured for task '{task_type.value}'. Configure it in Settings."
            )
        if not config.provider.enabled:
            raise ProviderConfigurationError(
                f"The provider for task '{task_type.value}' is disabled."
            )
        return config

    def resolve_for_task(self, task_type: TaskType) -> tuple[TaskModelConfiguration, BaseAIProvider]:
        config = self.get_task_configuration(task_type)
        return config, self.instantiate(config.provider)
