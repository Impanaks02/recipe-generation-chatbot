from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ingredient, IngredientAlias


class IngredientRepository:
    @staticmethod
    def create(db: Session, canonical_name: str, category: str, description: Optional[str] = None, is_allergen: bool = False) -> Ingredient:
        ingredient = Ingredient(canonical_name=canonical_name, category=category, description=description, is_allergen=is_allergen)
        db.add(ingredient)
        db.flush()
        return ingredient

    @staticmethod
    def get_by_name(db: Session, canonical_name: str) -> Optional[Ingredient]:
        return db.scalar(select(Ingredient).where(Ingredient.canonical_name == canonical_name))

    @staticmethod
    def get_by_alias(db: Session, alias: str) -> Optional[Ingredient]:
        statement = select(Ingredient).join(IngredientAlias).where(IngredientAlias.alias == alias)
        return db.scalar(statement)

    @staticmethod
    def list(db: Session, skip: int = 0, limit: int = 100) -> list[Ingredient]:
        return list(db.scalars(select(Ingredient).order_by(Ingredient.canonical_name).offset(skip).limit(limit)).all())

    @staticmethod
    def add_alias(db: Session, ingredient: Ingredient, alias: str) -> IngredientAlias:
        record = IngredientAlias(ingredient=ingredient, alias=alias)
        db.add(record)
        db.flush()
        return record
