"""add project research summary and article seo metadata

Revision ID: 7b1f2c9d4a10
Revises: e8f34834a14e
Create Date: 2026-12-08 15:05:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = '7b1f2c9d4a10'
down_revision: str | None = 'e8f34834a14e'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('projects', schema=None) as batch_op:
        batch_op.add_column(sa.Column('research_summary', sa.Text(), nullable=False, server_default=''))

    with op.batch_alter_table('articles', schema=None) as batch_op:
        batch_op.add_column(sa.Column('seo_metadata', sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('articles', schema=None) as batch_op:
        batch_op.drop_column('seo_metadata')

    with op.batch_alter_table('projects', schema=None) as batch_op:
        batch_op.drop_column('research_summary')
