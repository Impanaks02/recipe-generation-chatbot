from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Numeric, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Substitution(Base):
    __tablename__ = "substitutions"
    __table_args__ = (
        CheckConstraint("ingredient_id <> substitute_id", name="different_ingredients"),
        UniqueConstraint("ingredient_id", "substitute_id", name="uq_substitutions_ingredient_id_substitute_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id", ondelete="CASCADE"), nullable=False, index=True)
    substitute_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id", ondelete="CASCADE"), nullable=False, index=True)
    culinary_role: Mapped[Optional[str]] = mapped_column(String(120))
    substitution_ratio: Mapped[Optional[float]] = mapped_column(Numeric(8, 3))
    compatibility_notes: Mapped[Optional[str]] = mapped_column(Text)
    # {"hi": "..."} translations of compatibility_notes
    notes_translations: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    dietary_tags: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    ingredient: Mapped[Ingredient] = relationship(back_populates="substitutions_as_original", foreign_keys=[ingredient_id])
    substitute: Mapped[Ingredient] = relationship(back_populates="substitutions_as_alternative", foreign_keys=[substitute_id])
