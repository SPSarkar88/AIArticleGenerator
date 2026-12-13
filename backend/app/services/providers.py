from __future__ import annotations

import time
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ai.model_registry import DEFAULT_BASE_URLS, PROVIDER_CLASSES, ModelRegistry
from app.ai.providers.base import ProviderError
from app.core.encryption import get_secret_store
from app.models.ai import AIModel, AIProvider, TaskModelConfiguration
from app.models.enums import ProviderKind, TaskType
from app.schemas.providers import (
    ProviderCreate,
    ProviderTestRequest,
    ProviderTestResult,
    ProviderUpdate,
    TaskModelConfigUpsert,
)
from app.services.errors import ConflictError, NotFoundError, ValidationError


class ProviderService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list(self) -> list[AIProvider]:
        return list(self.db.scalars(select(AIProvider).order_by(AIProvider.name)))

    def get(self, provider_id: int) -> AIProvider:
        provider = self.db.get(AIProvider, provider_id)
        if provider is None:
            raise NotFoundError("Provider not found.")
        return provider

    def create(self, payload: ProviderCreate) -> AIProvider:
        existing = self.db.scalar(select(AIProvider).where(AIProvider.name == payload.name))
        if existing is not None:
            raise ConflictError("A provider with this name already exists.")
        if payload.is_default:
            self.db.execute(update(AIProvider).values(is_default=False))
        provider = AIProvider(
            name=payload.name,
            kind=payload.kind,
            base_url=payload.base_url or DEFAULT_BASE_URLS[payload.kind],
            api_key_encrypted=get_secret_store().encrypt(payload.api_key),
            enabled=payload.enabled,
            is_default=payload.is_default,
            capabilities=payload.capabilities
            or {
                "streaming": True,
                "model_discovery": True,
                "direct_integration": payload.kind is not ProviderKind.OPENROUTER,
            },
            notes=payload.notes,
        )
        self.db.add(provider)
        self.db.commit()
        self.db.refresh(provider)
        return provider

    def update(self, provider_id: int, payload: ProviderUpdate) -> AIProvider:
        provider = self.get(provider_id)
        data = payload.model_dump(exclude_unset=True)
        api_key = data.pop("api_key", None)
        if api_key is not None:
            provider.api_key_encrypted = get_secret_store().encrypt(api_key) if api_key else None
        if data.get("is_default"):
            self.db.execute(
                update(AIProvider)
                .where(AIProvider.id != provider.id)
                .values(is_default=False)
            )
        for key, value in data.items():
            if value is not None:
                setattr(provider, key, value)
        self.db.commit()
        self.db.refresh(provider)
        return provider

    def delete(self, provider_id: int) -> None:
        provider = self.get(provider_id)
        in_use = self.db.scalar(
            select(TaskModelConfiguration.id).where(
                TaskModelConfiguration.provider_id == provider.id
            )
        )
        if in_use:
            raise ConflictError("This provider is assigned to one or more tasks. Reassign them first.")
        self.db.delete(provider)
        self.db.commit()

    async def test_connection(self, payload: ProviderTestRequest) -> ProviderTestResult:
        if payload.provider_id is not None:
            provider = self.get(payload.provider_id)
            kind = provider.kind
            base_url = payload.base_url or provider.base_url
            api_key = payload.api_key
            if api_key is None and provider.api_key_encrypted:
                api_key = get_secret_store().decrypt(provider.api_key_encrypted)
        elif payload.kind is not None:
            kind = payload.kind
            base_url = payload.base_url or DEFAULT_BASE_URLS[kind]
            api_key = payload.api_key
        else:
            raise ValidationError("Provide provider_id or kind to test a connection.")

        provider_class = PROVIDER_CLASSES[kind]
        instance = provider_class(base_url=base_url, api_key=api_key)
        started = time.perf_counter()
        try:
            models = await instance.list_models()
        except ProviderError as exc:
            return ProviderTestResult(
                ok=False,
                message=str(exc)[:500],
                latency_ms=round((time.perf_counter() - started) * 1000, 1),
                details={"code": exc.code},
            )
        except Exception as exc:  # noqa: BLE001
            return ProviderTestResult(
                ok=False,
                message=f"Connection test failed: {exc}"[:500],
                latency_ms=round((time.perf_counter() - started) * 1000, 1),
            )
        return ProviderTestResult(
            ok=True,
            message=f"Connected successfully. {len(models)} model(s) discovered.",
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
            models_found=len(models),
            details={"provider_kind": kind.value, "models": [model.model_id for model in models[:10]]},
        )

    async def discover_models(self, provider_id: int) -> list[AIModel]:
        provider = self.get(provider_id)
        registry = ModelRegistry(self.db)
        instance = registry.instantiate(provider, ignore_disabled=True)
        discovered = await instance.list_models()
        existing = {
            model.model_id: model
            for model in self.db.scalars(
                select(AIModel).where(AIModel.provider_id == provider.id)
            )
        }
        for item in discovered:
            if not item.model_id:
                continue
            model = existing.get(item.model_id)
            if model is None:
                model = AIModel(provider_id=provider.id, model_id=item.model_id)
                self.db.add(model)
                existing[item.model_id] = model
            model.display_name = item.display_name or item.model_id
            model.context_window = item.context_window
            model.capabilities = item.capabilities
            if item.input_cost_per_million is not None:
                model.input_cost_per_million = item.input_cost_per_million
            if item.output_cost_per_million is not None:
                model.output_cost_per_million = item.output_cost_per_million
        provider.capabilities = {
            **provider.capabilities,
            "model_discovery": True,
            "last_discovery_at": datetime.now(UTC).isoformat(),
        }
        self.db.commit()
        return list(
            self.db.scalars(
                select(AIModel)
                .where(AIModel.provider_id == provider.id)
                .order_by(AIModel.model_id)
            )
        )

    def models(self, provider_id: int | None = None) -> list[AIModel]:
        statement = select(AIModel).order_by(AIModel.model_id)
        if provider_id is not None:
            statement = statement.where(AIModel.provider_id == provider_id)
        return list(self.db.scalars(statement))

    def task_configs(self) -> list[dict]:
        configs = list(
            self.db.scalars(
                select(TaskModelConfiguration).order_by(TaskModelConfiguration.task_type)
            )
        )
        return [
            {
                "id": config.id,
                "task_type": config.task_type,
                "provider_id": config.provider_id,
                "model_identifier": config.model_identifier,
                "system_instructions": config.system_instructions,
                "temperature": config.temperature,
                "top_p": config.top_p,
                "max_output_tokens": config.max_output_tokens,
                "timeout_seconds": config.timeout_seconds,
                "max_retries": config.max_retries,
                "stream": config.stream,
                "extra_parameters": config.extra_parameters,
                "provider_name": config.provider.name if config.provider else None,
                "provider_kind": config.provider.kind if config.provider else None,
            }
            for config in configs
        ]

    def upsert_task_config(self, payload: TaskModelConfigUpsert) -> dict:
        provider = self.get(payload.provider_id)
        if not provider.enabled:
            raise ValidationError("Enable the provider before assigning it to a task.")
        if not payload.model_identifier.strip():
            raise ValidationError("A model identifier is required.")
        config = self.db.scalar(
            select(TaskModelConfiguration).where(
                TaskModelConfiguration.task_type == payload.task_type
            )
        )
        if config is None:
            config = TaskModelConfiguration(task_type=payload.task_type)
            self.db.add(config)
        for key, value in payload.model_dump(exclude={"task_type"}).items():
            setattr(config, key, value)
        self.db.commit()
        self.db.refresh(config)
        return self.task_configs()[next(
            index
            for index, item in enumerate(self.task_configs())
            if item["id"] == config.id
        )]

    def delete_task_config(self, task_type: TaskType) -> None:
        config = self.db.scalar(
            select(TaskModelConfiguration).where(
                TaskModelConfiguration.task_type == task_type
            )
        )
        if config is None:
            raise NotFoundError("Task model configuration not found.")
        self.db.delete(config)
        self.db.commit()

    @staticmethod
    def provider_defaults() -> list[dict]:
        return [
            {
                "kind": kind.value,
                "default_base_url": default_url,
                "supports_streaming": True,
                "supports_model_discovery": True,
            }
            for kind, default_url in DEFAULT_BASE_URLS.items()
        ]
