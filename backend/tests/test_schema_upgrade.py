from __future__ import annotations

from sqlalchemy import create_engine, inspect, text

from app.core.schema_upgrade import (
    LEGACY_PROMPT_PROJECT_VERSION_INDEX,
    ensure_schema,
)
from app.models.base import Base


def test_ensure_schema_drops_legacy_project_version_index(tmp_path) -> None:  # noqa: ANN001
    engine = create_engine(f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                f"CREATE UNIQUE INDEX {LEGACY_PROMPT_PROJECT_VERSION_INDEX} "
                "ON prompt_versions (project_id, version_no)"
            )
        )

    ensure_schema(engine)

    indexes = {
        index["name"] for index in inspect(engine).get_indexes("prompt_versions")
    }
    assert LEGACY_PROMPT_PROJECT_VERSION_INDEX not in indexes
    assert "ix_prompt_versions_article_version" in indexes
    assert "ix_prompt_versions_article_id" in indexes

    # Running the upgrade again must not fail or recreate the legacy index.
    ensure_schema(engine)
    indexes_after = {
        index["name"] for index in inspect(engine).get_indexes("prompt_versions")
    }
    assert LEGACY_PROMPT_PROJECT_VERSION_INDEX not in indexes_after
    engine.dispose()
