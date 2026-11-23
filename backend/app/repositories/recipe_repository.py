from __future__ import annotations

from typing import Optional

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Recipe, RecipeIngredient, RecipeStep


class RecipeRepository:
    @staticmethod
    def create(db: Session, recipe: Recipe) -> Recipe:
        db.add(recipe)
        db.flush()
        return recipe

    @staticmethod
    def get_by_id(db: Session, recipe_id: uuid.UUID) -> Optional[Recipe]:
        statement = (
            select(Recipe)
            .options(
                selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient),
                selectinload(Recipe.steps),
                selectinload(Recipe.unmatched_ingredients),
            )
            .where(Recipe.id == recipe_id)
        )
        return db.scalar(statement)

    @staticmethod
    def list(db: Session, skip: int = 0, limit: int = 20) -> list[Recipe]:
        statement = select(Recipe).order_by(Recipe.name).offset(skip).limit(limit)
        return list(db.scalars(statement).all())

    @staticmethod
    def find_by_ingredient_ids(db: Session, ingredient_ids: list[int], skip: int = 0, limit: int = 20) -> list[Recipe]:
        statement = (
            select(Recipe)
            .join(RecipeIngredient)
            .where(RecipeIngredient.ingredient_id.in_(ingredient_ids))
            .distinct()
            .order_by(Recipe.name)
            .offset(skip)
            .limit(limit)
        )
        return list(db.scalars(statement).all()) if ingredient_ids else []

    @staticmethod
    def get_steps(db: Session, recipe_id: uuid.UUID) -> list[RecipeStep]:
        statement = select(RecipeStep).where(RecipeStep.recipe_id == recipe_id).order_by(RecipeStep.step_number)
        return list(db.scalars(statement).all())
