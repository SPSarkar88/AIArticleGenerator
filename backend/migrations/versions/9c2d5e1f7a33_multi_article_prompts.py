"""make articles first-class and scope prompts per article

Revision ID: 9c2d5e1f7a33
Revises: 7b1f2c9d4a10
Create Date: 2026-12-10 10:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = '9c2d5e1f7a33'
down_revision: str | None = '7b1f2c9d4a10'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A project is a series and can contain many articles. Articles need their
    # own topic/brief so each one can have a distinct prompt and content.
    with op.batch_alter_table('articles', schema=None) as batch_op:
        batch_op.add_column(sa.Column('topic', sa.String(length=300), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('brief', sa.Text(), nullable=False, server_default=''))

    # Prompt versions are now scoped to an article. The legacy project-level
    # uniqueness constraint would block multiple articles having version 1.
    with op.batch_alter_table('prompt_versions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('article_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            'fk_prompt_versions_article_id',
            'articles',
            ['article_id'],
            ['id'],
            ondelete='CASCADE',
        )
        batch_op.create_index('ix_prompt_versions_article_id', ['article_id'], unique=False)
        batch_op.create_index(
            'ix_prompt_versions_article_version',
            ['article_id', 'version_no'],
            unique=True,
        )
        try:
            batch_op.drop_index('ix_prompt_versions_project_version')
        except Exception:  # noqa: BLE001 - index may not exist on fresh databases
            pass


def downgrade() -> None:
    with op.batch_alter_table('prompt_versions', schema=None) as batch_op:
        batch_op.drop_index('ix_prompt_versions_article_version')
        batch_op.drop_index('ix_prompt_versions_article_id')
        batch_op.drop_constraint('fk_prompt_versions_article_id', type_='foreignkey')
        batch_op.drop_column('article_id')
        batch_op.create_index(
            'ix_prompt_versions_project_version',
            ['project_id', 'version_no'],
            unique=True,
        )

    with op.batch_alter_table('articles', schema=None) as batch_op:
        batch_op.drop_column('brief')
        batch_op.drop_column('topic')
