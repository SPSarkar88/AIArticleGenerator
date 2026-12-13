from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest

# Configure the application before importing any app module. The engine and settings
# are created at import time, so this file must set the environment first.
_TEST_DB = Path(tempfile.gettempdir()) / f"editorial_workspace_test_{os.getpid()}.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"
os.environ["AUTO_CREATE_DB"] = "false"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["ENVIRONMENT"] = "test"
os.environ["ESTIMATE_MISSING_TOKENS"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.ai.model_registry import ModelRegistry  # noqa: E402
from app.ai.providers.base import ProviderResponse, ProviderUsage  # noqa: E402
from app.core.database import SessionLocal, engine  # noqa: E402
from app.core.seed import seed_defaults  # noqa: E402
from app.main import app  # noqa: E402
from app.models.ai import AIProvider  # noqa: E402
from app.models.base import Base  # noqa: E402
from app.models.enums import ProviderKind  # noqa: E402


class FakeProvider:
    """Deterministic provider used only by tests; it never performs network calls."""

    kind = ProviderKind.OLLAMA

    def __init__(self) -> None:
        self.responses: list[str] = []
        self.usages: list[ProviderUsage | None] = []
        self.finish_reasons: list[str | None] = []
        self.stream_chunks: list[list[str]] = []
        self.stream_finish_reasons: list[str | None] = []
        self.requests = []

    async def generate(self, request):  # noqa: ANN001
        self.requests.append(request)
        content = self.responses.pop(0) if self.responses else "# Test Article\n\nDefault content."
        usage = self.usages.pop(0) if self.usages else ProviderUsage()
        finish_reason = self.finish_reasons.pop(0) if self.finish_reasons else "stop"
        return ProviderResponse(
            content=content,
            model=request.model,
            finish_reason=finish_reason,
            usage=usage,
        )

    async def list_models(self):  # noqa: ANN201
        return []

    async def stream(self, request):  # noqa: ANN001, ANN201
        self.requests.append(request)
        if self.stream_chunks:
            chunks = self.stream_chunks.pop(0)
            usage = self.usages.pop(0) if self.usages else ProviderUsage()
            for text in chunks:
                yield SimpleNamespace(
                    text=text,
                    finish_reason=None,
                    usage=None,
                    provider_request_id=None,
                )
            finish_reason = (
                self.stream_finish_reasons.pop(0) if self.stream_finish_reasons else "stop"
            )
            yield SimpleNamespace(
                text="", finish_reason=finish_reason, usage=usage, provider_request_id=None
            )
            return
        response = await self.generate(request)
        yield SimpleNamespace(
            text=response.content,
            finish_reason=response.finish_reason,
            usage=response.usage,
            provider_request_id=None,
        )


@pytest.fixture()
def fake_provider(monkeypatch: pytest.MonkeyPatch) -> FakeProvider:
    provider = FakeProvider()

    def resolve_for_task(self, task_type):  # noqa: ANN001, ANN202
        with SessionLocal() as db:
            record = db.scalar(select(AIProvider).where(AIProvider.kind == ProviderKind.OLLAMA))
            if record is None:
                raise RuntimeError("Ollama provider was not seeded")
            config = SimpleNamespace(
                model_identifier="test-model",
                system_instructions="Test system instructions.",
                temperature=0.2,
                top_p=1.0,
                max_output_tokens=4000,
                timeout_seconds=30,
                max_retries=0,
                stream=False,
                extra_parameters={},
                provider=record,
                provider_id=record.id,
            )
        return config, provider

    monkeypatch.setattr(ModelRegistry, "resolve_for_task", resolve_for_task)
    return provider


@pytest.fixture()
def reset_database() -> Iterator[None]:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_defaults(db)
    yield


@pytest.fixture()
def client(reset_database: None) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def create_project(client: TestClient, topic: str = "Dependency injection in ASP.NET Core"):
    response = client.post(
        "/api/projects",
        json={
            "topic": topic,
            "content_type": "tutorial",
            "technology_stack": "ASP.NET Core",
            "target_audience": "professional developers",
            "skill_level": "intermediate",
            "context": "A practical, non-graphic software engineering tutorial.",
            "learning_objectives": "Explain DI lifetimes and registration patterns.",
            "prerequisites": "Basic C# knowledge.",
            "desired_length": "1500 words",
            "technical_depth": "practical depth",
            "writing_style": "clear and direct",
            "final_deliverable": "Markdown article",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_and_approve_prompt(client: TestClient, project_id: int) -> int:
    response = client.post(
        "/api/prompts/save",
        json={
            "project_id": project_id,
            "content": (
                "Write a practical ASP.NET Core tutorial about dependency injection. "
                "Explain service lifetimes, show realistic examples, and include testing advice."
            ),
            "source": "edited",
            "notes": "Test prompt",
        },
    )
    assert response.status_code == 200, response.text
    version_id = response.json()["id"]
    approved = client.post(
        f"/api/prompts/{project_id}/approve", json={"version_id": version_id}
    )
    assert approved.status_code == 200, approved.text
    return version_id


ARTICLE = """# Dependency Injection in ASP.NET Core

Dependency injection makes application components easier to test and evolve.

## Service lifetimes

Transient services are created for every request. Scoped services live for one request.
Singleton services live for the lifetime of the application.

## Registration example

```csharp
builder.Services.AddScoped<IOrderService, OrderService>();
```

This is a placeholder sentence.
"""

REVIEW_JSON = """{
  "overall_assessment": "The article is clear and technically accurate.",
  "strengths": ["Good structure", "Useful example"],
  "findings": [
    {
      "category": "clarity",
      "severity": "medium",
      "affected_section": "Service lifetimes",
      "explanation": "The placeholder should be replaced with a concrete note.",
      "original_excerpt": "This is a placeholder sentence.",
      "suggested_correction": "Choose a lifetime based on the service's state and concurrency requirements."
    }
  ],
  "missing_topics": [],
  "recommendations": ["Add one sentence about captive dependencies."],
  "category_scores": {"technical_accuracy": 0.92, "readability": 0.9}
}"""

CLEAN_REVIEW_JSON = """{
  "overall_assessment": "The updated article addresses the prior finding.",
  "strengths": ["Clear explanation"],
  "findings": [],
  "missing_topics": [],
  "recommendations": [],
  "category_scores": {"technical_accuracy": 0.95}
}"""
