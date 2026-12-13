from __future__ import annotations

from .conftest import ARTICLE, create_and_approve_prompt, create_project

METADATA_JSON = """{
  "title": "ASP.NET Core Dependency Injection Guide",
  "meta_description": "Learn ASP.NET Core dependency injection lifetimes, registration, and testing patterns with practical examples.",
  "slug": "aspnet-core-dependency-injection-guide",
  "keywords": ["asp.net core di", "service lifetimes", "dependency injection tutorial"],
  "social_title": "A Practical Guide to ASP.NET Core DI",
  "social_description": "Understand transient, scoped, and singleton lifetimes with realistic examples."
}"""


def test_research_source_lifecycle(client) -> None:  # noqa: ANN001
    project = create_project(client)
    created = client.post(
        f"/api/projects/{project['id']}/research-sources",
        json={
            "url": "https://learn.microsoft.com/aspnet/core/fundamentals/dependency-injection",
            "title": "Microsoft dependency injection docs",
            "excerpt": "Service lifetimes are transient, scoped, and singleton.",
        },
    )
    assert created.status_code == 201, created.text
    source = created.json()
    assert source["project_id"] == project["id"]
    assert source["safety_decision"] == "allow"
    assert source["retrieved_at"] is not None

    listed = client.get(f"/api/projects/{project['id']}/research-sources")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [source["id"]]

    deleted = client.delete(f"/api/projects/{project['id']}/research-sources/{source['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/projects/{project['id']}/research-sources").json() == []


def test_research_source_requires_content_and_respects_safety(client) -> None:  # noqa: ANN001
    project = create_project(client)
    empty = client.post(
        f"/api/projects/{project['id']}/research-sources",
        json={"url": "", "excerpt": ""},
    )
    assert empty.status_code == 422

    blocked = client.post(
        f"/api/projects/{project['id']}/research-sources",
        json={"url": "", "excerpt": "An explicit sexual story with graphic detail."},
    )
    assert blocked.status_code == 422
    assert blocked.json()["decision"] == "block"
    assert client.get(f"/api/projects/{project['id']}/research-sources").json() == []


def test_research_synthesis_requires_sources_then_records_execution(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client)

    empty = client.post(f"/api/projects/{project['id']}/research/synthesize", json={})
    assert empty.status_code == 409

    client.post(
        f"/api/projects/{project['id']}/research-sources",
        json={
            "url": "https://example.com/di",
            "title": "DI notes",
            "excerpt": "Scoped services are created once per request.",
        },
    )
    fake_provider.responses.append("## Themes\n\n- Scoped lifetimes match request scope.")
    response = client.post(
        f"/api/projects/{project['id']}/research/synthesize",
        json={"instructions": "Focus on lifetimes."},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source_count"] == 1
    assert "Scoped lifetimes" in body["summary"]
    assert body["safety"]["decision"] == "allow"
    assert body["execution_id"] > 0

    project_after = client.get(f"/api/projects/{project['id']}").json()
    assert project_after["research_summary"] == body["summary"]

    executions = client.get(f"/api/executions?project_id={project['id']}").json()
    assert executions[0]["task_type"] == "research_synthesis"


def test_metadata_generation_parses_and_persists(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client)
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.append(ARTICLE)
    generated = client.post("/api/articles/generate", json={"project_id": project["id"]})
    article_id = generated.json()["article"]["id"]

    fake_provider.responses.append(METADATA_JSON)
    response = client.post(f"/api/articles/{article_id}/metadata", json={"instructions": ""})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["metadata"]["slug"] == "aspnet-core-dependency-injection-guide"
    assert body["metadata"]["execution_id"] == body["execution_id"]
    assert body["safety"]["decision"] == "allow"

    article = client.get(f"/api/articles/{article_id}").json()
    assert article["seo_metadata"]["title"] == "ASP.NET Core Dependency Injection Guide"
    assert article["seo_metadata"]["keywords"][0] == "asp.net core di"

    usage = client.get(f"/api/articles/{article_id}/usage").json()
    tasks = {bucket["key"] for bucket in usage["by_task"]}
    assert "metadata_generation" in tasks


def test_metadata_generation_rejects_invalid_json(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client)
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.append(ARTICLE)
    article_id = client.post("/api/articles/generate", json={"project_id": project["id"]}).json()[
        "article"
    ]["id"]

    fake_provider.responses.append("not json at all")
    response = client.post(f"/api/articles/{article_id}/metadata", json={})
    assert response.status_code == 409
    assert client.get(f"/api/articles/{article_id}").json()["seo_metadata"] is None
