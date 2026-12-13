from __future__ import annotations

import json
import re
from typing import Any

DEFAULT_AUTHOR = "Editorial Team"
DEFAULT_TAGS = ["article", "guide", "tutorial", "best practices", "engineering"]

# Matches a leading YAML frontmatter block and the newline that follows it.
_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n.*?\r?\n---[ \t]*(?:\r?\n|$)", re.DOTALL)


def strip_frontmatter(content: str) -> str:
    """Return the Markdown body without a leading YAML frontmatter block."""

    match = _FRONTMATTER_RE.match(content)
    if match:
        return content[match.end() :]
    return content


def extract_frontmatter(content: str) -> str | None:
    """Return the leading frontmatter block, including its delimiters."""

    match = _FRONTMATTER_RE.match(content)
    return content[: match.end()].rstrip() if match else None


def has_frontmatter(content: str) -> bool:
    return bool(_FRONTMATTER_RE.match(content))


def _yaml_scalar(value: str) -> str:
    # JSON strings are valid YAML double-quoted scalars, so this safely escapes
    # quotes, colons, and newlines without a YAML dependency.
    return json.dumps(value, ensure_ascii=False)


def _keyword_list(metadata: dict[str, Any] | None) -> list[str]:
    if not metadata:
        return []
    raw = metadata.get("keywords")
    if isinstance(raw, str):
        return [item.strip() for item in raw.split(",") if item.strip()]
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    return []


def _description(metadata: dict[str, Any] | None, fallback: str, limit: int = 155) -> str:
    metadata = metadata or {}
    text = str(
        metadata.get("meta_description")
        or metadata.get("description")
        or metadata.get("social_description")
        or fallback
        or ""
    )
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[: limit - 1]
    boundary = cut.rfind(". ")
    if boundary > 40:
        return cut[: boundary + 1]
    return cut.rstrip() + "…"


def _clean_tags(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        tag = re.sub(r"\s+", " ", str(value)).strip()
        if not tag:
            continue
        key = tag.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(tag)
        if len(result) == 5:
            break
    return result


def _project_tags(project) -> list[str]:
    candidates: list[str] = []
    for value in (
        getattr(project, "technology_stack", ""),
        getattr(project, "topic", ""),
    ):
        for part in re.split(r"[,/;|]+", value or ""):
            part = part.strip()
            if part:
                candidates.append(part)
    return candidates


def author_for_project(project) -> str:
    settings = getattr(project, "settings", None)
    preferences = (getattr(settings, "metadata_preferences", None) or {}) if settings else {}
    author = str(preferences.get("author") or "").strip()
    return author or DEFAULT_AUTHOR


def build_article_frontmatter(
    *,
    project,
    metadata: dict[str, Any] | None,
    title: str,
) -> str:
    """Build a YAML frontmatter block from generated metadata.

    The metadata model supplies the search/social fields; missing values fall
    back to the article and project context so every article gets a usable block.
    """

    metadata = metadata or {}
    meta_title = str(metadata.get("title") or title).strip() or "Untitled article"
    description = _description(metadata, getattr(project, "context", "") or getattr(project, "topic", ""))
    keywords = _keyword_list(metadata)
    if not keywords:
        keywords = [str(getattr(project, "topic", "")).strip() or meta_title]
    tags = _clean_tags([*keywords, *_project_tags(project), *DEFAULT_TAGS])

    og_title = str(metadata.get("social_title") or meta_title).strip() or meta_title
    og_description = _description(
        {
            "meta_description": metadata.get("social_description")
            or metadata.get("meta_description")
        },
        description,
    )

    lines = [
        "---",
        f"title: {_yaml_scalar(meta_title)}",
        f"description: {_yaml_scalar(description)}",
        f"keywords: {_yaml_scalar(', '.join(keywords[:8]))}",
        f"author: {_yaml_scalar(author_for_project(project))}",
        "tags:",
        *[f"  - {_yaml_scalar(tag)}" for tag in tags],
        f"og:title: {_yaml_scalar(og_title)}",
        f"og:description: {_yaml_scalar(og_description)}",
        "og:type: article",
        "---",
    ]
    return "\n".join(lines)


def apply_frontmatter(content: str, frontmatter: str) -> str:
    """Replace any existing frontmatter and prepend the supplied block."""

    body = strip_frontmatter(content).lstrip("\r\n")
    return f"{frontmatter.rstrip()}\n\n{body}"
