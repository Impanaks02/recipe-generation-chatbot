from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database.dependencies import get_db
from app.models import Ingredient
from app.repositories.ingredient_repository import IngredientRepository
from app.schemas.ingredient import IngredientDetail, IngredientSummary

router = APIRouter(tags=["ingredients"])


@router.get("", response_model=list[IngredientSummary])
def list_ingredients(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[Ingredient]:
    return IngredientRepository.list(db, skip=skip, limit=limit)


@router.get("/{ingredient_id}", response_model=IngredientDetail)
def get_ingredient(ingredient_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    ingredient = db.scalar(select(Ingredient).options(selectinload(Ingredient.aliases)).where(Ingredient.id == ingredient_id))
    if ingredient is None:
        raise HTTPException(status_code=404, detail="Ingredient not found")
    return {
        "id": ingredient.id,
        "canonical_name": ingredient.canonical_name,
        "category": ingredient.category,
        "description": ingredient.description,
        "is_allergen": ingredient.is_allergen,
        "aliases": [alias.alias for alias in ingredient.aliases],
    }
