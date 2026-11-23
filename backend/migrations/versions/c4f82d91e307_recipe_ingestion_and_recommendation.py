"""Recipe ingestion review metadata and embedding refresh support.

Revision ID: c4f82d91e307
Revises: b010c2967347
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "c4f82d91e307"
down_revision: Union[str, None] = "b010c2967347"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("recipes", sa.Column("source_url", sa.String(length=1024), nullable=True))
    op.add_column("recipes", sa.Column("source_identifier", sa.String(length=200), nullable=True))
    op.add_column("recipe_ingredients", sa.Column("original_description", sa.Text(), nullable=True))
    op.add_column("recipe_ingredients", sa.Column("parsed_name", sa.String(length=200), nullable=True))
    op.add_column("recipe_embeddings", sa.Column("content_hash", sa.String(length=64), nullable=True))
    op.create_table(
        "unmatched_recipe_ingredients",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("recipe_id", sa.Uuid(), nullable=False),
        sa.Column("original_description", sa.Text(), nullable=False),
        sa.Column("parsed_name", sa.String(length=200), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("unit", sa.String(length=40), nullable=True),
        sa.Column("preparation_note", sa.String(length=240), nullable=True),
        sa.Column("is_optional", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("review_status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("corrected_ingredient_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["corrected_ingredient_id"], ["ingredients.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_unmatched_recipe_ingredients")),
    )
    op.create_index("ix_unmatched_recipe_ingredients_recipe_id", "unmatched_recipe_ingredients", ["recipe_id"])
    op.create_index("ix_unmatched_recipe_ingredients_status", "unmatched_recipe_ingredients", ["review_status"])
    op.create_table(
        "dataset_ingestion_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_file", sa.String(length=1024), nullable=False),
        sa.Column("dataset_format", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("records_seen", sa.Integer(), nullable=False),
        sa.Column("imported", sa.Integer(), nullable=False),
        sa.Column("skipped_duplicates", sa.Integer(), nullable=False),
        sa.Column("invalid", sa.Integer(), nullable=False),
        sa.Column("unmatched_ingredients", sa.Integer(), nullable=False),
        sa.Column("report", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_ingestion_runs")),
    )


def downgrade() -> None:
    op.drop_table("dataset_ingestion_runs")
    op.drop_index("ix_unmatched_recipe_ingredients_status", table_name="unmatched_recipe_ingredients")
    op.drop_index("ix_unmatched_recipe_ingredients_recipe_id", table_name="unmatched_recipe_ingredients")
    op.drop_table("unmatched_recipe_ingredients")
    op.drop_column("recipe_embeddings", "content_hash")
    op.drop_column("recipe_ingredients", "parsed_name")
    op.drop_column("recipe_ingredients", "original_description")
    op.drop_column("recipes", "source_url")
    op.drop_column("recipes", "source_identifier")
