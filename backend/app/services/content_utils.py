from __future__ import annotations

import re

DEFAULT_PROMPT_TEMPLATE = """Create a **{content_type}** on **{topic}** using **{technology_stack}** for **{target_audience}**.

**Context:** {context}

**Learning objectives:** Explain what the reader will learn and what they will build.

**Topics to cover:**
- Introduction and terminology
- Core concepts and benefits
- Architecture and key components
- Relevant design principles
- Step-by-step implementation
- Practical project implementation
- Best practices and common mistakes
- Testing and conclusion

**Requirements:**
- Desired length: {desired_length}
- Technical depth: {technical_depth}
- Prerequisites: {prerequisites}
- Use realistic examples and code where relevant.
- Explain important engineering decisions.
- Avoid repetition and unsupported claims.

**Final deliverable:** {final_deliverable}"""


def render_default_prompt(project, topic: str | None = None) -> str:
    values = {
        "content_type": project.content_type,
        "topic": topic or project.topic,
        "technology_stack": project.technology_stack or "the stated technology stack",
        "target_audience": project.target_audience or "technical readers",
        "context": project.context or "Not specified.",
        "desired_length": project.desired_length or "A focused, practical article",
        "technical_depth": project.technical_depth or "Intermediate",
        "prerequisites": project.prerequisites or "Basic familiarity with the topic",
        "final_deliverable": project.final_deliverable or "A polished Markdown article",
    }
    return DEFAULT_PROMPT_TEMPLATE.format(**values)


def detect_prompt_conflicts(project_text: str, technical_depth: str, target_audience: str) -> list[str]:
    text = project_text.lower()
    depth = technical_depth.lower()
    audience = target_audience.lower()
    conflicts: list[str] = []
    if any(word in audience for word in ("beginner", "novice", "newcomer")) and any(
        word in depth for word in ("expert", "advanced", "deep dive")
    ):
        conflicts.append(
            "The target audience is described as beginner-level while the requested technical depth is advanced."
        )
    if any(word in depth for word in ("expert", "advanced")) and any(
        word in text for word in ("no prior knowledge", "absolute beginner", "first-time")
    ):
        conflicts.append(
            "The prompt asks for advanced depth while also assuming no prior knowledge."
        )
    short_request = any(word in text for word in ("short", "brief", "concise", "under 1000 words"))
    long_request = any(
        word in text
        for word in ("comprehensive", "in-depth", "exhaustive", "5000 words", "long-form")
    )
    if short_request and long_request:
        conflicts.append(
            "The requested length mixes short-form and comprehensive/long-form requirements."
        )
    if "no code" in text and any(word in text for word in ("implementation", "step-by-step code")):
        conflicts.append("The prompt requests implementation code while also excluding code.")
    return conflicts


def render_article_context(project, article) -> str:
    """Render the series/project brief plus this article's own topic and brief.

    Every article prompt includes this block so the model always receives the
    project-level brief data even when an approved writing prompt omits it.
    """

    def value(raw, fallback: str) -> str:
        text = (raw or "").strip()
        return text or fallback

    topic = (getattr(article, "topic", "") or "").strip() or project.topic
    brief = (getattr(article, "brief", "") or "").strip() or "None provided."
    return f"""## Series / project brief
Series: {project.topic}
Content type: {value(project.content_type, "Technical article")}
Technology stack: {value(project.technology_stack, "Not specified")}
Target audience: {value(project.target_audience, "Technical readers")}
Skill level: {value(project.skill_level, "Not specified")}
Series context: {value(project.context, "Not specified")}
Learning objectives: {value(project.learning_objectives, "Not specified")}
Prerequisites: {value(project.prerequisites, "Not specified")}
Desired length: {value(project.desired_length, "Not specified")}
Technical depth: {value(project.technical_depth, "Not specified")}
Writing style: {value(project.writing_style, "Clear and direct")}
Final deliverable: {value(project.final_deliverable, "Markdown article")}

## This article
Topic: {topic}
Brief: {brief}"""


def strip_outer_fence(content: str) -> str:
    stripped = content.strip()
    match = re.match(r"^```(?:markdown|md)?\s*\n(.*)\n```$", stripped, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return stripped


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\w'-]+\b", text))


def body_word_count(text: str) -> int:
    """Word count for the article body, excluding any YAML frontmatter."""

    from app.services.frontmatter import strip_frontmatter

    return word_count(strip_frontmatter(text))


# Providers report output truncation with different stop-reason names.
TRUNCATION_FINISH_REASONS = {
    "length",
    "max_tokens",
    "max_output_tokens",
    "max_output",
    "max_tokens_reached",
}


def is_truncated_finish_reason(finish_reason: str | None) -> bool:
    if not finish_reason:
        return False
    normalized = finish_reason.strip().lower()
    return normalized in TRUNCATION_FINISH_REASONS or "max_token" in normalized


def response_truncated(result: object) -> bool:
    """Return True when a model response hit its configured output limit.

    Some providers omit the stop reason, so token usage versus the configured
    limit is used as a fallback.
    """

    provider_response = getattr(result, "provider_response", None)
    if is_truncated_finish_reason(getattr(provider_response, "finish_reason", None)):
        return True
    usage = getattr(provider_response, "usage", None)
    output_tokens = getattr(usage, "output_tokens", None) if usage is not None else None
    execution = getattr(result, "execution", None)
    snapshot = getattr(execution, "configuration_snapshot", None) or {}
    limit = snapshot.get("max_output_tokens")
    try:
        return bool(limit and output_tokens and int(output_tokens) >= int(limit))
    except (TypeError, ValueError):
        return False


def reading_time_minutes(words: int) -> int:
    return max(1, round(words / 220)) if words else 0


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:80] or "article"
