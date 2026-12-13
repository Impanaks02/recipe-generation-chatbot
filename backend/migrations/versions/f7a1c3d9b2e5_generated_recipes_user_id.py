"""Link generated recipes to the user who created them.

Revision ID: f7a1c3d9b2e5
Revises: e6217d0f4b12

Existing rows keep user_id NULL (they were created anonymously) and stay readable by id, as before.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f7a1c3d9b2e5"
down_revision: Union[str, None] = "e6217d0f4b12"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("generated_recipes", sa.Column("user_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_generated_recipes_user_id_users", "generated_recipes", "users", ["user_id"], ["id"], ondelete="CASCADE"
    )
    op.create_index("ix_generated_recipes_user_id_created_at", "generated_recipes", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_generated_recipes_user_id_created_at", table_name="generated_recipes")
    op.drop_constraint("fk_generated_recipes_user_id_users", "generated_recipes", type_="foreignkey")
    op.drop_column("generated_recipes", "user_id")
