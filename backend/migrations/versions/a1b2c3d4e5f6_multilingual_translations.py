"""multilingual translations columns

Revision ID: a1b2c3d4e5f6
Revises: f7a1c3d9b2e5
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1b2c3d4e5f6"
down_revision = "f7a1c3d9b2e5"
branch_labels = None
depends_on = None

_COLUMNS = [
    ("ingredients", "translations"),
    ("recipes", "translations"),
    ("generated_recipes", "translations"),
    ("substitutions", "notes_translations"),
]


def upgrade() -> None:
    for table, column in _COLUMNS:
        op.add_column(table, sa.Column(column, postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False))


def downgrade() -> None:
    for table, column in reversed(_COLUMNS):
        op.drop_column(table, column)
