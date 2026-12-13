from __future__ import annotations

import logging

from sqlalchemy import Engine, inspect, text

logger = logging.getLogger("editorial.schema")

# Unique index created by the original single-article schema. It blocks two
# articles in the same project from both having prompt version 1.
LEGACY_PROMPT_PROJECT_VERSION_INDEX = "ix_prompt_versions_project_version"


def ensure_schema(engine: Engine) -> None:
    """Apply small additive schema upgrades for existing local databases.

    ``Base.metadata.create_all`` creates missing tables but never alters existing
    ones. Local installs often rely on automatic database creation, so the new
    article/prompt columns are added and the legacy project-level prompt
    uniqueness index is removed here idempotently. Alembic remains the source of
    truth for managed deployments.
    """

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "articles" not in tables or "prompt_versions" not in tables:
        return

    article_columns = {column["name"] for column in inspector.get_columns("articles")}
    prompt_columns = {
        column["name"] for column in inspector.get_columns("prompt_versions")
    }
    prompt_indexes = {
        index["name"] for index in inspector.get_indexes("prompt_versions")
    }

    statements: list[str] = []
    if "topic" not in article_columns:
        statements.append(
            "ALTER TABLE articles ADD COLUMN topic VARCHAR(300) NOT NULL DEFAULT ''"
        )
    if "brief" not in article_columns:
        statements.append(
            "ALTER TABLE articles ADD COLUMN brief TEXT NOT NULL DEFAULT ''"
        )
    if "article_id" not in prompt_columns:
        statements.append("ALTER TABLE prompt_versions ADD COLUMN article_id INTEGER")

    # The legacy constraint must be removed even when article_id already exists,
    # otherwise per-article version numbering collides across articles in the
    # same project.
    if LEGACY_PROMPT_PROJECT_VERSION_INDEX in prompt_indexes:
        statements.append(
            f"DROP INDEX IF EXISTS {LEGACY_PROMPT_PROJECT_VERSION_INDEX}"
        )
    if "ix_prompt_versions_article_id" not in prompt_indexes:
        statements.append(
            "CREATE INDEX IF NOT EXISTS ix_prompt_versions_article_id "
            "ON prompt_versions (article_id)"
        )
    if "ix_prompt_versions_article_version" not in prompt_indexes:
        statements.append(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_prompt_versions_article_version "
            "ON prompt_versions (article_id, version_no)"
        )

    if not statements:
        return
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
    logger.info("Applied %s additive schema upgrade(s)", len(statements))
