from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.ai import GenerationExecution, TokenUsage
from app.models.enums import ExecutionStatus, TaskType

from .conftest import create_project


def _create_article(client: TestClient, project_id: int, topic: str) -> dict:
    response = client.post(
        f"/api/articles/by-project/{project_id}",
        json={"topic": topic, "brief": f"Draft brief for {topic}."},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _save_and_approve_for_article(client: TestClient, article_id: int) -> int:
    saved = client.post(
        "/api/prompts/save",
        json={
            "article_id": article_id,
            "content": (
                "Write a deep-dive article for this specific article in the series. "
                "Use realistic examples and explain the engineering decisions."
            ),
            "source": "edited",
            "notes": "Per-article prompt",
        },
    )
    assert saved.status_code == 200, saved.text
    version_id = saved.json()["id"]
    approved = client.post(
        f"/api/prompts/by-article/{article_id}/approve", json={"version_id": version_id}
    )
    assert approved.status_code == 200, approved.text
    return version_id


def test_project_holds_many_articles_with_scoped_prompts(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Microservices with .NET")

    first = _create_article(client, project["id"], "Service discovery in .NET")
    second = _create_article(client, project["id"], "Resilience with Polly")

    listed = client.get(f"/api/articles/by-project/{project['id']}/all")
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()["items"]] == [first["id"], second["id"]]

    first_prompt = _save_and_approve_for_article(client, first["id"])
    second_prompt = _save_and_approve_for_article(client, second["id"])

    first_versions = client.get(f"/api/prompts/by-article/{first['id']}/versions")
    second_versions = client.get(f"/api/prompts/by-article/{second['id']}/versions")
    assert [item["id"] for item in first_versions.json()] == [first_prompt]
    assert [item["id"] for item in second_versions.json()] == [second_prompt]

    generated_a = client.post("/api/articles/generate", json={"article_id": first["id"]})
    assert generated_a.status_code == 200, generated_a.text
    generated_b = client.post("/api/articles/generate", json={"article_id": second["id"]})
    assert generated_b.status_code == 200, generated_b.text

    finalized_a = client.post(f"/api/articles/{first['id']}/finalize")
    assert finalized_a.status_code == 200, finalized_a.text
    assert finalized_a.json()["status"] == "finalized"

    project_after_first = client.get(f"/api/projects/{project['id']}").json()
    assert project_after_first["status"] != "finalized"
    assert project_after_first["article_count"] == 2
    assert project_after_first["finalized_article_count"] == 1

    finalized_b = client.post(f"/api/articles/{second['id']}/finalize")
    assert finalized_b.status_code == 200, finalized_b.text

    project_after_both = client.get(f"/api/projects/{project['id']}").json()
    assert project_after_both["status"] == "finalized"
    assert project_after_both["finalized_article_count"] == 2


def test_article_scoped_safety_status(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Scoped safety checks")
    article = _create_article(client, project["id"], "One article only")
    _save_and_approve_for_article(client, article["id"])
    generated = client.post("/api/articles/generate", json={"article_id": article["id"]})
    assert generated.status_code == 200, generated.text

    status = client.get(
        f"/api/projects/{project['id']}/safety-status?article_id={article['id']}"
    )
    assert status.status_code == 200, status.text
    body = status.json()
    assert body["article_id"] == article["id"]
    # Not finalized yet, so export readiness reports the article-level reason.
    assert body["export_ready"] is False
    assert any("not finalized" in reason.lower() for reason in body["reasons"])


def _record_tokens(
    project_id: int,
    article_id: int | None,
    input_tokens: int,
    output_tokens: int,
    *,
    task_type: TaskType = TaskType.ARTICLE_WRITING,
) -> None:
    with SessionLocal() as db:
        execution = GenerationExecution(
            project_id=project_id,
            article_id=article_id,
            task_type=task_type,
            provider="ollama",
            model_identifier="test-model",
            status=ExecutionStatus.SUCCESS,
            trace_id=uuid.uuid4().hex,
        )
        db.add(execution)
        db.flush()
        db.add(
            TokenUsage(
                execution_id=execution.id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
                usage_source="provider_reported",
            )
        )
        db.commit()


def test_usage_is_measured_by_article_project_and_all(client) -> None:  # noqa: ANN001
    project = create_project(client, topic="Usage across scopes")
    first = _create_article(client, project["id"], "First article")
    second = _create_article(client, project["id"], "Second article")

    _record_tokens(project["id"], first["id"], 100, 50)
    _record_tokens(project["id"], second["id"], 200, 25)
    _record_tokens(project["id"], None, 10, 5, task_type=TaskType.OUTLINE_GENERATION)

    other_project = create_project(client, topic="A different series")
    other_article = _create_article(client, other_project["id"], "Other article")
    _record_tokens(other_project["id"], other_article["id"], 1000, 500)

    article_scope = client.get(f"/api/usage/summary?article_id={first['id']}")
    assert article_scope.status_code == 200, article_scope.text
    article_body = article_scope.json()
    assert article_body["scope"] == "article"
    assert article_body["article_id"] == first["id"]
    assert article_body["totals"]["executions"] == 1
    assert article_body["totals"]["input_tokens"] == 100
    assert article_body["totals"]["output_tokens"] == 50
    assert article_body["by_article"] == []

    project_scope = client.get(f"/api/usage/summary?project_id={project['id']}")
    assert project_scope.status_code == 200, project_scope.text
    project_body = project_scope.json()
    assert project_body["scope"] == "project"
    assert project_body["totals"]["executions"] == 3
    assert project_body["totals"]["input_tokens"] == 310
    assert project_body["totals"]["output_tokens"] == 80
    per_article = {
        bucket["key"]: (bucket["input_tokens"], bucket["output_tokens"])
        for bucket in project_body["by_article"]
    }
    assert per_article == {
        str(first["id"]): (100, 50),
        str(second["id"]): (200, 25),
        "unassigned": (10, 5),
    }

    all_scope = client.get("/api/usage/summary")
    assert all_scope.status_code == 200, all_scope.text
    all_body = all_scope.json()
    assert all_body["scope"] == "all"
    assert all_body["totals"]["executions"] == 4
    assert all_body["totals"]["input_tokens"] == 1310
    assert all_body["totals"]["output_tokens"] == 580
    assert {bucket["key"] for bucket in all_body["by_project"]} == {
        str(project["id"]),
        str(other_project["id"]),
    }


METADATA_JSON = """{
  "title": "A focused article title",
  "meta_description": "A concise search description for the article.",
  "slug": "focused-article-title",
  "keywords": ["one", "two", "three", "four", "five"],
  "social_title": "A focused article title",
  "social_description": "A short social description."
}"""


def test_article_prompts_include_project_and_article_brief(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Brief-aware generation")
    article = _create_article(client, project["id"], "Service discovery with Consul")
    _save_and_approve_for_article(client, article["id"])

    fake_provider.responses.extend(
        [
            "# Outline\n\n## Introduction\n\n- Basics",
            "# Service discovery with Consul\n\nA complete article body.",
            METADATA_JSON,
        ]
    )

    generated = client.post("/api/articles/generate", json={"article_id": article["id"]})
    assert generated.status_code == 200, generated.text

    outline_prompt = fake_provider.requests[0].prompt
    writing_prompt = fake_provider.requests[1].prompt
    for prompt in (outline_prompt, writing_prompt):
        assert "## Series / project brief" in prompt
        assert "Series context: A practical, non-graphic software engineering tutorial." in prompt
        assert "Learning objectives: Explain DI lifetimes and registration patterns." in prompt
        assert "Prerequisites: Basic C# knowledge." in prompt
        assert "## This article" in prompt
        assert "Topic: Service discovery with Consul" in prompt
        assert "Brief: Draft brief for Service discovery with Consul." in prompt


def test_generation_restarts_when_model_asks_for_missing_text(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Missing text handling")
    article = _create_article(client, project["id"], "Graceful continuation")
    _save_and_approve_for_article(client, article["id"])

    fake_provider.responses.extend(
        [
            "# Outline\n\n## Introduction",
            (
                "The article text appears to be missing from your message. Please paste the "
                "final portion of the article so I can continue from exactly where it stops."
            ),
            "# Graceful continuation\n\nThis is the real article body.",
            METADATA_JSON,
        ]
    )

    generated = client.post("/api/articles/generate", json={"article_id": article["id"]})
    assert generated.status_code == 200, generated.text
    content = generated.json()["article"]["content"]
    assert "appears to be missing" not in content
    assert "This is the real article body." in content

    retry_prompt = fake_provider.requests[2].prompt
    assert "Write the complete article" in retry_prompt
    assert "Begin the article immediately" in retry_prompt
    assert "Final portion of the article so far" not in retry_prompt


def test_empty_truncated_first_response_retries_with_larger_output_budget(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Empty truncated response")
    article = _create_article(client, project["id"], "Retry with more room")
    _save_and_approve_for_article(client, article["id"])

    fake_provider.responses.extend(
        [
            "# Outline\n\n## Introduction",
            "",
            "# Retry with more room\n\nThe retry produced the article body.",
            METADATA_JSON,
        ]
    )
    fake_provider.finish_reasons.extend(["stop", "length", "stop", "stop"])

    generated = client.post("/api/articles/generate", json={"article_id": article["id"]})
    assert generated.status_code == 200, generated.text
    assert "The retry produced the article body." in generated.json()["article"]["content"]

    first_attempt = fake_provider.requests[1]
    retry_attempt = fake_provider.requests[2]
    assert "Final portion of the article so far" not in retry_attempt.prompt
    assert "Begin the article immediately" in retry_attempt.prompt
    assert retry_attempt.max_tokens is not None
    assert first_attempt.max_tokens is not None
    assert retry_attempt.max_tokens > first_attempt.max_tokens
