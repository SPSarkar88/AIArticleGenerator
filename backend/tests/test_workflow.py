from __future__ import annotations

from app.ai.providers.base import ProviderUsage

from .conftest import (
    ARTICLE,
    CLEAN_REVIEW_JSON,
    REVIEW_JSON,
    create_and_approve_prompt,
    create_project,
)


def test_prompt_article_review_and_export_flow(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client)
    prompt_id = create_and_approve_prompt(client, project["id"])

    versions = client.get(f"/api/prompts/{project['id']}/versions")
    assert versions.status_code == 200
    assert versions.json()[0]["id"] == prompt_id

    fake_provider.responses.append("# Outline\n\n## Service lifetimes\n\n- Lifetimes\n- Registration")
    fake_provider.responses.append(ARTICLE)
    fake_provider.usages.append(ProviderUsage())
    fake_provider.usages.append(ProviderUsage(input_tokens=1200, output_tokens=800))
    generated = client.post("/api/articles/generate", json={"project_id": project["id"]})
    assert generated.status_code == 200, generated.text
    body = generated.json()
    article_id = body["article"]["id"]
    assert body["execution_id"] is not None
    assert body["article"]["content"].startswith("---\n")
    assert "# Dependency Injection" in body["article"]["content"]
    assert body["article"]["version_count"] == 1

    usage = client.get(f"/api/articles/{article_id}/usage")
    assert usage.status_code == 200
    totals = usage.json()["totals"]
    assert totals["input_tokens"] == 1200
    assert totals["output_tokens"] == 800
    assert totals["total_tokens"] == 2000

    edited_content = ARTICLE.replace(
        "This is a placeholder sentence.",
        "Singleton services must not depend on scoped services.",
    )
    edited = client.put(
        f"/api/articles/{article_id}",
        json={"content": edited_content, "version_note": "Clarify lifetimes"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["version_count"] == 2

    # The review is bound to the exact current article version.
    fake_provider.responses.append(REVIEW_JSON)
    review_response = client.post("/api/reviews/generate", json={"article_id": article_id})
    assert review_response.status_code == 200, review_response.text
    review = review_response.json()["review"]
    assert review["article_version_id"] == edited.json()["current_version_id"]
    assert len(review["findings"]) == 1
    finding_id = review["findings"][0]["id"]

    applied = client.post(
        f"/api/reviews/{review['id']}/apply",
        json={
            "finding_ids": [finding_id],
            "corrections": {
                str(finding_id): "Choose a lifetime based on the service's state and concurrency requirements."
            },
            "version_note": "Applied review finding",
        },
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["article_version_id"] != review["article_version_id"]
    assert applied.json()["article"]["version_count"] == 3

    # A completed review is no longer required to finalize; safety checks still run.
    fake_provider.responses.append(CLEAN_REVIEW_JSON)
    second_review = client.post("/api/reviews/generate", json={"article_id": article_id})
    assert second_review.status_code == 200, second_review.text
    second_prompt = fake_provider.requests[-1].prompt
    assert "Accepted findings from the previous review" in second_prompt
    assert "Choose a lifetime based on the service's state and concurrency requirements." in second_prompt
    assert "This is a placeholder sentence." not in second_prompt

    finalized = client.post(f"/api/articles/{article_id}/finalize")
    assert finalized.status_code == 200, finalized.text
    assert finalized.json()["status"] == "finalized"

    status = client.get(f"/api/projects/{project['id']}/safety-status")
    assert status.status_code == 200
    assert status.json()["export_ready"] is True

    exported = client.get(f"/api/exports/{article_id}")
    assert exported.status_code == 200, exported.text
    assert exported.headers["content-type"].startswith("text/markdown")
    assert exported.text.startswith("---\n")
    assert "# Dependency Injection" in exported.text
    assert exported.headers["X-Export-Draft"] == "false"


def test_finalize_and_export_do_not_require_a_review(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Finalize without review")
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.extend(["# Outline\n\n## Lifetimes", ARTICLE])
    fake_provider.usages.extend([ProviderUsage(), ProviderUsage()])
    fake_provider.finish_reasons.extend(["stop", "stop"])
    generated = client.post("/api/articles/generate", json={"project_id": project["id"]})
    assert generated.status_code == 200, generated.text
    article_id = generated.json()["article"]["id"]

    finalized = client.post(f"/api/articles/{article_id}/finalize")
    assert finalized.status_code == 200, finalized.text
    assert finalized.json()["status"] == "finalized"

    status = client.get(f"/api/projects/{project['id']}/safety-status")
    assert status.status_code == 200
    assert status.json()["export_ready"] is True

    exported = client.get(f"/api/exports/{article_id}")
    assert exported.status_code == 200, exported.text
    assert exported.text.startswith("---\n")
    assert exported.headers["X-Export-Draft"] == "false"


def test_review_cannot_apply_to_an_older_version(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client)
    create_and_approve_prompt(client, project["id"])

    fake_provider.responses.append(ARTICLE)
    generated = client.post("/api/articles/generate", json={"project_id": project["id"]})
    article_id = generated.json()["article"]["id"]

    fake_provider.responses.append(REVIEW_JSON)
    review = client.post("/api/reviews/generate", json={"article_id": article_id}).json()["review"]

    newer = ARTICLE.replace("This is a placeholder sentence.", "A newer sentence.")
    client.put(f"/api/articles/{article_id}", json={"content": newer})

    stale = client.post(
        f"/api/reviews/{review['id']}/apply",
        json={"finding_ids": [review["findings"][0]["id"]]},
    )
    assert stale.status_code == 409
    assert "older article version" in stale.json()["message"]


def test_draft_export_is_blocked_by_default(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Testing draft export policy")
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.append(ARTICLE)
    generated = client.post("/api/articles/generate", json={"project_id": project["id"]})
    article_id = generated.json()["article"]["id"]

    blocked = client.get(f"/api/exports/{article_id}")
    assert blocked.status_code == 409
    assert blocked.json()["error"] == "export_blocked"

    enabled = client.put(
        f"/api/projects/{project['id']}",
        json={"settings": {"allow_draft_export": True}},
    )
    assert enabled.status_code == 200, enabled.text

    draft = client.get(f"/api/exports/{article_id}")
    assert draft.status_code == 200, draft.text
    assert draft.headers["X-Export-Draft"] == "true"


def test_article_continues_when_provider_omits_stop_reason_but_hits_limit(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Long article continuation without a stop reason")
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.append("# Outline\n\n## Lifetimes")
    fake_provider.responses.append(
        "# Dependency Injection\n\n" + "This paragraph covers the first half of the guide. " * 80
    )
    fake_provider.responses.append("\n\n## Registration\n\nThis part completes the article.")
    # The provider omits finish reasons; hitting the token limit must still trigger
    # a continuation so the stored article is not cut in half.
    fake_provider.usages.extend(
        [ProviderUsage(), ProviderUsage(output_tokens=4000), ProviderUsage()]
    )
    fake_provider.finish_reasons.extend([None, None, "stop"])

    generated = client.post("/api/articles/generate", json={"project_id": project["id"]})
    assert generated.status_code == 200, generated.text
    content = generated.json()["article"]["content"]
    assert "first half of the guide" in content
    assert content.endswith("This part completes the article.")

    executions = client.get(f"/api/executions?project_id={project['id']}").json()
    writing = [item for item in executions if item["task_type"] == "article_writing"]
    assert len(writing) == 2
    assert all(item["article_version_id"] for item in writing)


def test_missing_provider_usage_is_null_not_zero(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Usage null handling for local models")
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.append("# Outline\n\n## Lifetimes")
    fake_provider.responses.append(ARTICLE)
    # No usage is attached, simulating a provider that does not report tokens.
    generated = client.post("/api/articles/generate", json={"project_id": project["id"]})
    assert generated.status_code == 200, generated.text
    article_id = generated.json()["article"]["id"]

    usage = client.get(f"/api/articles/{article_id}/usage").json()
    assert usage["totals"]["input_tokens"] is None
    assert usage["totals"]["output_tokens"] is None
    assert usage["totals"]["total_tokens"] is None
    # Outline generation, article writing, and attempted metadata generation all
    # ran without provider usage.
    assert usage["totals"]["unavailable_executions"] == 3


def test_review_sends_system_schema_and_parses_noisy_structured_output(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Review prompt and JSON normalization")
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.extend(["# Outline\n\n## Lifetimes", ARTICLE])
    article_id = client.post("/api/articles/generate", json={"project_id": project["id"]}).json()[
        "article"
    ]["id"]

    noisy_review = """<think>Checking {braces} inside reasoning before answering.</think>
Here is the review {summary}:
```json
{
  "overall_assessment": "Solid tutorial with one clarity gap.",
  "strengths": ["Clear code", null],
  "findings": [
    {
      "category": "clarity",
      "severity": "Major",
      "affected_section": null,
      "explanation": "Replace placeholder wording.",
      "original_excerpt": null,
      "suggested_correction": null
    }
  ],
  "missing_topics": null,
  "recommendations": ["Explain captive dependencies."],
  "category_scores": {
    "technical_accuracy": "90%",
    "code quality": 8,
    "architecture": 0.75,
    "coverage_and_completeness": "n/a",
    "unknown": "n/a"
  }
}
```
Let me know if you need anything else {thanks}."""
    fake_provider.responses.append(noisy_review)
    response = client.post("/api/reviews/generate", json={"article_id": article_id})
    assert response.status_code == 200, response.text

    review_request = fake_provider.requests[-1]
    assert '"overall_assessment"' in review_request.system_prompt
    assert '"category_scores"' in review_request.system_prompt
    for key in (
        "technical_accuracy",
        "code_correctness",
        "architecture_consistency",
        "coverage_completeness",
        "readability",
        "repetition",
        "best_practices",
        "examples",
        "seo_metadata",
    ):
        assert f'"{key}"' in review_request.prompt

    review = response.json()["review"]
    assert review["status"] == "completed"
    assert review["strengths"] == ["Clear code"]
    assert review["missing_topics"] == []
    assert review["category_scores"]["technical_accuracy"] == 0.9
    assert review["category_scores"]["code_correctness"] == 0.8
    assert review["category_scores"]["architecture_consistency"] == 0.75
    assert "unknown" not in review["category_scores"]
    assert review["findings"][0]["severity"] == "high"
    assert review["findings"][0]["affected_section"] == ""
    assert review["findings"][0]["original_excerpt"] == ""


def test_review_retries_when_truncated_by_token_limit(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Review retry on reasoning token exhaustion")
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.extend(["# Outline\n\n## Lifetimes", ARTICLE])
    fake_provider.usages.extend([ProviderUsage(), ProviderUsage()])
    fake_provider.finish_reasons.extend(["stop", "stop"])
    article_id = client.post("/api/articles/generate", json={"project_id": project["id"]}).json()[
        "article"
    ]["id"]

    # First review attempt exhausts max_tokens on reasoning; retry gets a larger budget.
    fake_provider.responses.extend(["", REVIEW_JSON])
    fake_provider.usages.extend(
        [
            ProviderUsage(input_tokens=5000, output_tokens=4000, reasoning_tokens=4000),
            ProviderUsage(input_tokens=5020, output_tokens=1800, reasoning_tokens=1200),
        ]
    )
    fake_provider.finish_reasons.extend(["length", "stop"])

    response = client.post("/api/reviews/generate", json={"article_id": article_id})
    assert response.status_code == 200, response.text
    assert response.json()["review"]["status"] == "completed"
    assert fake_provider.requests[-2].max_tokens == 4000
    assert fake_provider.requests[-1].max_tokens >= 12000


def test_review_reports_token_exhaustion_and_schema_errors_clearly(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="Review failure reporting")
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.extend(["# Outline\n\n## Lifetimes", ARTICLE])
    fake_provider.usages.extend([ProviderUsage(), ProviderUsage()])
    fake_provider.finish_reasons.extend(["stop", "stop"])
    article_id = client.post("/api/articles/generate", json={"project_id": project["id"]}).json()[
        "article"
    ]["id"]

    # Persistent token exhaustion surfaces an actionable error instead of generic invalid JSON.
    fake_provider.responses.extend(["", '{"overall_assessment": "Cut off'])
    fake_provider.usages.extend(
        [
            ProviderUsage(input_tokens=5000, output_tokens=4000, reasoning_tokens=4000),
            ProviderUsage(input_tokens=5020, output_tokens=12000, reasoning_tokens=11950),
        ]
    )
    fake_provider.finish_reasons.extend(["length", "length"])
    exhausted = client.post("/api/reviews/generate", json={"article_id": article_id})
    assert exhausted.status_code == 422
    assert "Max output tokens" in exhausted.json()["message"]
    assert "reasoning tokens" in exhausted.json()["message"]

    # Wrong JSON schema records a failed review and keeps project out of review_completed.
    fake_provider.responses.extend(
        ['{"articleTitle": "Wrong schema"}', '{"articleTitle": "Still wrong"}']
    )
    fake_provider.usages.extend([ProviderUsage(), ProviderUsage()])
    fake_provider.finish_reasons.extend(["stop", "stop"])
    wrong_schema = client.post("/api/reviews/generate", json={"article_id": article_id})
    assert wrong_schema.status_code == 422
    assert "required review schema" in wrong_schema.json()["message"]

    reviews = client.get(f"/api/articles/{article_id}/reviews").json()
    assert len(reviews) == 2
    assert all(item["status"] == "failed" for item in reviews)
    project_after = client.get(f"/api/projects/{project['id']}").json()
    assert project_after["status"] == "review_pending"


def test_rewrite_article_uses_accepted_findings_and_supports_continuation(client, fake_provider) -> None:  # noqa: ANN001
    project = create_project(client, topic="AI rewrite from accepted review findings")
    create_and_approve_prompt(client, project["id"])
    fake_provider.responses.extend(["# Outline\n\n## Lifetimes", ARTICLE])
    fake_provider.usages.extend([ProviderUsage(), ProviderUsage()])
    fake_provider.finish_reasons.extend(["stop", "stop"])
    article = client.post("/api/articles/generate", json={"project_id": project["id"]}).json()["article"]
    article_id = article["id"]

    multi_finding_review = """{
      "overall_assessment": "Needs two targeted fixes.",
      "strengths": ["Good code"],
      "findings": [
        {
          "category": "clarity",
          "severity": "medium",
          "affected_section": "Service lifetimes",
          "explanation": "Replace the placeholder sentence.",
          "original_excerpt": "This is a placeholder sentence.",
          "suggested_correction": "Explain captive dependencies clearly."
        },
        {
          "category": "examples",
          "severity": "low",
          "affected_section": "Registration example",
          "explanation": "Optional extra example.",
          "original_excerpt": "",
          "suggested_correction": "Add a transient service registration."
        }
      ],
      "missing_topics": ["Captive dependencies"],
      "recommendations": ["Add a short warning about scoped services inside singletons."],
      "category_scores": {"technical_accuracy": 0.9}
    }"""
    fake_provider.responses.append(multi_finding_review)
    fake_provider.usages.append(ProviderUsage())
    fake_provider.finish_reasons.append("stop")
    review = client.post("/api/reviews/generate", json={"article_id": article_id}).json()["review"]
    finding_accepted, finding_rejected = review["findings"]

    # Cannot rewrite before accepting at least one finding.
    no_accepted = client.post(f"/api/reviews/{review['id']}/rewrite", json={})
    assert no_accepted.status_code == 422
    assert "Accept at least one review finding" in no_accepted.json()["message"]

    # Accept the first finding and reject the second.
    assert (
        client.patch(
            f"/api/reviews/{review['id']}/findings/{finding_accepted['id']}",
            json={"status": "accepted"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/reviews/{review['id']}/findings/{finding_rejected['id']}",
            json={"status": "rejected"},
        ).status_code
        == 200
    )

    # Simulate a multi-part rewrite (first chunk truncated, second finishes).
    fake_provider.responses.extend(
        [
            "# Dependency Injection in ASP.NET Core\n\n## Service lifetimes\n\nAvoid captive dependencies.",
            "\n\n## Registration example\n\nUpdated registration section.",
        ]
    )
    fake_provider.usages.extend(
        [
            ProviderUsage(input_tokens=800, output_tokens=4000),
            ProviderUsage(input_tokens=600, output_tokens=200),
        ]
    )
    fake_provider.finish_reasons.extend(["length", "stop"])

    rewritten = client.post(
        f"/api/reviews/{review['id']}/rewrite",
        json={
            "instructions": "Keep examples concise.",
            "include_recommendations": True,
            "version_note": "AI rewrite from accepted finding",
        },
    )
    assert rewritten.status_code == 200, rewritten.text
    body = rewritten.json()
    assert body["applied_finding_ids"] == [finding_accepted["id"]]
    assert body["article"]["version_count"] == 2
    assert body["article_version_id"] != review["article_version_id"]
    assert "Avoid captive dependencies." in body["article"]["content"]
    assert body["article"]["content"].endswith("Updated registration section.")
    assert body["safety"]["decision"] == "allow"

    # Prompt sent to writer included the accepted finding + recommendation, not the rejected one.
    writer_prompt = fake_provider.requests[-2].prompt
    assert "Replace the placeholder sentence." in writer_prompt
    assert "Optional extra example." not in writer_prompt
    assert "Captive dependencies" in writer_prompt
    assert "Keep examples concise." in writer_prompt
    # The rewrite must start from the previous article, not from scratch.
    assert "## Previous article" in writer_prompt
    assert "Dependency injection makes application components easier to test and evolve." in writer_prompt
    assert "revise it in place" in writer_prompt
    assert "YAML frontmatter block" in writer_prompt
    assert "---\ntitle:" not in writer_prompt.split("## Previous article", 1)[1].split("## Output requirements", 1)[0]

    # Continuation requests repeat the source article and accepted findings.
    continuation_prompt = fake_provider.requests[-1].prompt
    assert "## Rewritten article so far" in continuation_prompt
    assert "## Previous article" in continuation_prompt
    assert "Dependency injection makes application components easier to test and evolve." in continuation_prompt
    assert "Replace the placeholder sentence." in continuation_prompt
    assert "Avoid captive dependencies." in continuation_prompt

    # Stale review cannot rewrite once a new article version is active.
    stale = client.post(f"/api/reviews/{review['id']}/rewrite", json={})
    assert stale.status_code == 409
    assert "older article version" in stale.json()["message"]
