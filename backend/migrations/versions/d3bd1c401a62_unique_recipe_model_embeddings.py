"""Prevent duplicate recipe vectors for a model.

Revision ID: d3bd1c401a62
Revises: c4f82d91e307
"""
from typing import Sequence, Union

from alembic import op

revision: str = "d3bd1c401a62"
down_revision: Union[str, None] = "c4f82d91e307"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_recipe_embeddings_recipe_id_embedding_model",
        "recipe_embeddings",
        ["recipe_id", "embedding_model"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_recipe_embeddings_recipe_id_embedding_model",
        "recipe_embeddings",
        type_="unique",
    )
