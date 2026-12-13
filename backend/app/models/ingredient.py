from __future__ import annotations

from typing import Optional

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class Ingredient(TimestampMixin, Base):
    __tablename__ = "ingredients"

    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    is_allergen: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    # Display names per language code, e.g. {"hi": "टमाटर"}; the English canonical_name stays the identifier.
    translations: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), default=dict, server_default=text("'{}'"), nullable=False
    )

    aliases: Mapped[list[IngredientAlias]] = relationship(back_populates="ingredient", cascade="all, delete-orphan", order_by="IngredientAlias.alias")
    user_ingredients: Mapped[list[UserIngredient]] = relationship(back_populates="ingredient")
    recipe_ingredients: Mapped[list[RecipeIngredient]] = relationship(back_populates="ingredient")
    substitutions_as_original: Mapped[list[Substitution]] = relationship(
        back_populates="ingredient", foreign_keys="Substitution.ingredient_id", cascade="all, delete-orphan"
    )
    substitutions_as_alternative: Mapped[list[Substitution]] = relationship(
        back_populates="substitute", foreign_keys="Substitution.substitute_id", cascade="all, delete-orphan"
    )


class IngredientAlias(Base):
    __tablename__ = "ingredient_aliases"
    __table_args__ = (UniqueConstraint("alias", name="uq_ingredient_aliases_alias"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id", ondelete="CASCADE"), nullable=False, index=True)
    alias: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    ingredient: Mapped[Ingredient] = relationship(back_populates="aliases")
