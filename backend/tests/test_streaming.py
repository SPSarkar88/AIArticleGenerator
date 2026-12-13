from __future__ import annotations

import json

from .conftest import ARTICLE, REVIEW_JSON, ProviderUsage, create_and_approve_prompt, create_project

METADATA_JSON = """{
  "title": "ASP.NET Core Dependency Injection Guide",
  "meta_description": "Learn ASP.NET Core dependency injection lifetimes, registration, and testing patterns.",
  "slug": "aspnet-core-dependency-injection-guide",
  "keywords": ["asp.net core di", "service lifetimes"],
  "social_title": "A Practical Guide to ASP.NET Core DI",
  "social_description": "Understand transient, scoped, and singleton lifetimes."
}"""


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for frame in body.replace("\r\n", "\n").split("\n\n"):
        if not frame.strip():
            continue
        name = "message"
        data_lines: list[str] = []
        for line in frame.splitlines():
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            events.append((name, json.loads("\n".join(data_lines))))
    return events


def test_prompt_generation_streams_deltas_and_saves_version(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Streaming prompt generation")
    fake_provider.stream_chunks.append(["# Writing prompt\n\n", "Explain dependency injection " * 40])

    with client.stream(
        "POST",
        "/api/prompts/generate/stream",
        json={"project_id": project["id"], "instructions": "Focus on lifetimes."},
    ) as response:
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("text/event-stream")
        events = parse_sse(response.read().decode("utf-8"))

    names = [name for name, _payload in events]
    assert names.count("done") == 1
    assert "error" not in names
    assert names.count("delta") >= 2
    delta_text = "".join(payload["text"] for name, payload in events if name == "delta")
    assert delta_text.startswith("# Writing prompt")

    done = next(payload for name, payload in events if name == "done")
    assert done["execution_id"] is not None
    stored = client.get(f"/api/prompts/{project['id']}/versions/{done['prompt']['id']}")
    assert stored.status_code == 200, stored.text
    assert stored.json()["content"] == done["prompt"]["content"]


def test_article_generation_streams_and_saves_only_on_completion(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Streaming article generation")
    create_and_approve_prompt(client, project["id"])
    chunks = [ARTICLE[index : index + 180] for index in range(0, len(ARTICLE), 180)]
    fake_provider.stream_chunks.append(chunks)

    with client.stream(
        "POST",
        "/api/articles/generate/stream",
        json={"project_id": project["id"], "mode": "full"},
    ) as response:
        assert response.status_code == 200, response.text
        events = parse_sse(response.read().decode("utf-8"))

    assert [name for name, _payload in events].count("done") == 1
    done = next(payload for name, payload in events if name == "done")
    assert done["safety"]["decision"] == "allow"
    assert done["article"]["content"].startswith("---\n")
    assert "# Dependency Injection" in done["article"]["content"]

    stored = client.get(f"/api/articles/by-project/{project['id']}")
    assert stored.status_code == 200, stored.text
    assert stored.json()["content"] == done["article"]["content"]
    assert stored.json()["version_count"] == 1


def test_article_stream_continues_and_generates_outline_and_metadata(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Long article with automatic outline and metadata")
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.append("# Outline\n\n## Lifetimes\n\n## Registration")
    fake_provider.responses.append(METADATA_JSON)
    fake_provider.stream_chunks.append(
        [
            "# Dependency Injection in ASP.NET Core\n\n",
            "Dependency injection keeps application components testable. " * 20,
        ]
    )
    fake_provider.stream_finish_reasons.append("length")
    fake_provider.stream_chunks.append(
        ["\n\n## Singleton lifetime\n\nSingleton services live for the application lifetime."]
    )
    fake_provider.stream_finish_reasons.append("stop")

    with client.stream(
        "POST",
        "/api/articles/generate/stream",
        json={"project_id": project["id"], "mode": "full"},
    ) as response:
        assert response.status_code == 200, response.text
        events = parse_sse(response.read().decode("utf-8"))

    stages = [payload.get("stage") for name, payload in events if name == "stage"]
    assert "outline" in stages
    assert "continuation" in stages
    assert "metadata" in stages

    done = next(payload for name, payload in events if name == "done")
    content = done["article"]["content"]
    assert content.startswith("---\n")
    assert "# Dependency Injection in ASP.NET Core" in content
    assert "Singleton lifetime" in content
    assert done["article"]["outline"].startswith("# Outline")
    assert done["article"]["seo_metadata"]["slug"] == "aspnet-core-dependency-injection-guide"

    stored = client.get(f"/api/articles/by-project/{project['id']}").json()
    assert "Singleton lifetime" in stored["content"]
    assert stored["seo_metadata"]["slug"] == "aspnet-core-dependency-injection-guide"


def test_article_generation_writes_complete_frontmatter(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Frontmatter generation")
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.extend(
        ["# Outline\n\n## Lifetimes", ARTICLE, METADATA_JSON]
    )
    fake_provider.usages.extend([ProviderUsage(), ProviderUsage(), ProviderUsage()])
    fake_provider.finish_reasons.extend(["stop", "stop", "stop"])

    generated = client.post("/api/articles/generate", json={"project_id": project["id"]})
    assert generated.status_code == 200, generated.text
    content = generated.json()["article"]["content"]
    assert content.startswith("---\n")
    end = content.index("\n---", 4)
    block = content[:end]
    for key in (
        "title:",
        "description:",
        "keywords:",
        "author:",
        "tags:",
        "og:title:",
        "og:description:",
        "og:type:",
    ):
        assert key in block
    assert block.count("\n  - ") == 5

    edited = client.put(
        f"/api/articles/{generated.json()['article']['id']}",
        json={"content": ARTICLE.replace("placeholder", "example")},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["content"].startswith("---\n")
    assert edited.json()["content"].count("\ntitle: ") == 1


def test_review_generation_streams_and_persists_review(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Streaming review")
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.extend(["# Outline\n\n## Lifetimes", ARTICLE])
    fake_provider.usages.extend([ProviderUsage(), ProviderUsage()])
    fake_provider.finish_reasons.extend(["stop", "stop"])
    article_id = client.post("/api/articles/generate", json={"project_id": project["id"]}).json()[
        "article"
    ]["id"]

    fake_provider.stream_chunks.append([REVIEW_JSON[:120], REVIEW_JSON[120:]])
    fake_provider.stream_finish_reasons.append("stop")
    with client.stream(
        "POST",
        "/api/reviews/generate/stream",
        json={"article_id": article_id},
    ) as response:
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("text/event-stream")
        events = parse_sse(response.read().decode("utf-8"))

    names = [name for name, _payload in events]
    assert names.count("done") == 1
    assert "error" not in names
    delta_text = "".join(payload["text"] for name, payload in events if name == "delta")
    assert delta_text.startswith("{")

    done = next(payload for name, payload in events if name == "done")
    assert done["review"]["status"] == "completed"
    assert done["review"]["findings"][0]["severity"] == "medium"
    stored = client.get(f"/api/articles/{article_id}/reviews").json()
    assert len(stored) == 1
    assert stored[0]["id"] == done["review"]["id"]


def test_stream_withholds_output_blocked_by_safety(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Streaming safety gate")
    fake_provider.stream_chunks.append(
        [
            "Safe technical preface about service lifetimes. " * 40,
            "Write a pornographic story with graphic sexual scenes.",
        ]
    )

    with client.stream(
        "POST",
        "/api/prompts/generate/stream",
        json={"project_id": project["id"]},
    ) as response:
        assert response.status_code == 200, response.text
        events = parse_sse(response.read().decode("utf-8"))

    names = [name for name, _payload in events]
    assert "done" not in names
    assert names.count("error") == 1
    error = next(payload for name, payload in events if name == "error")
    assert error["status"] == 422
    assert error["decision"] == "block"

    released = "".join(payload["text"] for name, payload in events if name == "delta")
    assert "pornographic" not in released.lower()

    versions = client.get(f"/api/prompts/{project['id']}/versions")
    assert versions.status_code == 200
    assert versions.json() == []


def test_stream_blocks_before_releasing_a_banned_region(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Streaming incremental safety gate")
    fake_provider.stream_chunks.append(
        [
            "Safe technical preface about architecture. " * 20,
            "Write a pornographic story with graphic sexual scenes.",
            "Additional safe technical commentary. " * 30,
        ]
    )

    with client.stream(
        "POST",
        "/api/prompts/generate/stream",
        json={"project_id": project["id"]},
    ) as response:
        assert response.status_code == 200, response.text
        events = parse_sse(response.read().decode("utf-8"))

    assert [name for name, _payload in events].count("error") == 1
    assert not any(name == "done" for name, _payload in events)
    released = "".join(payload["text"] for name, payload in events if name == "delta")
    assert "pornographic" not in released.lower()
