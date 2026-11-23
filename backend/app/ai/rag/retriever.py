from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.data_ingestion.embedding_service import semantic_search
from app.data_ingestion.embeddings import EmbeddingUnavailable
from app.models import Recipe, RecipeIngredient
from app.schemas.generation import GenerationRequest
from app.services.ingredient_normalizer import IngredientNormalizer


def retrieve_references(db: Session, request: GenerationRequest, limit: int = 5) -> list[dict[str, object]]:
    query = " ".join([*(request.ingredients), request.cuisine or "", " ".join(request.dietary_preferences)]).strip()
    rows: list[tuple[Recipe, float | None]] = []
    try:
        rows = semantic_search(db, query, limit=30, cuisine=request.cuisine)
    except (EmbeddingUnavailable, OSError, RuntimeError):
        rows = []
    if rows:
        recipe_scores = rows
    else:
        # Lexical fallback uses real rows only and preserves the cuisine restriction.
        statement = select(Recipe).options(selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient))
        if request.cuisine:
            statement = statement.where(func.lower(func.trim(Recipe.cuisine)) == request.cuisine.casefold())
        statement = statement.order_by(Recipe.name).limit(100)
        recipe_scores = [(recipe, None) for recipe in db.scalars(statement).all()]

    selected: list[tuple[Recipe, float | None, int]] = []
    normalizer = IngredientNormalizer(db)
    normalized = normalizer.normalize_many(request.ingredients)
    ingredient_ids = {item.ingredient_id for item in normalized if item.ingredient_id is not None}
    blocked_ids = {item.ingredient_id for item in normalizer.normalize_many(request.allergies + request.excluded_ingredients)
                   if item.ingredient_id is not None}
    for recipe, similarity in recipe_scores:
        if request.cuisine and (not recipe.cuisine or recipe.cuisine.casefold() != request.cuisine.casefold()):
            continue
        if request.dietary_preferences and not all(recipe.dietary_tags.get(tag) is True for tag in request.dietary_preferences):
            continue
        if request.max_preparation_time is not None and (recipe.preparation_time is None or recipe.preparation_time > request.max_preparation_time):
            continue
        if request.max_cooking_time is not None and (recipe.cooking_time is None or recipe.cooking_time > request.max_cooking_time):
            continue
        if blocked_ids.intersection(link.ingredient_id for link in recipe.ingredients):
            continue
        matched = sum(1 for link in recipe.ingredients if link.ingredient_id in ingredient_ids)
        selected.append((recipe, similarity, matched))
    selected.sort(key=lambda row: (-row[2], -(row[1] or 0), row[0].name.casefold()))
    output = []
    for recipe, similarity, _ in selected[:limit]:
        output.append({
            "id": str(recipe.id), "name": recipe.name, "cuisine": recipe.cuisine,
            "similarity": round(similarity, 5) if similarity is not None else None,
            "ingredients": [{"name": link.ingredient.canonical_name, "quantity": float(link.quantity) if link.quantity is not None else None,
                             "unit": link.unit, "optional": link.is_optional} for link in recipe.ingredients],
            "instructions": [step.instruction for step in recipe.steps],
            "preparation_time": recipe.preparation_time, "cooking_time": recipe.cooking_time,
        })
    return output
