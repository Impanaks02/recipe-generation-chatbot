from __future__ import annotations

from typing import Optional

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from sqlalchemy.orm import Session

from app.data_ingestion.embedding_service import semantic_search
from app.data_ingestion.embeddings import EmbeddingUnavailable
from app.database.dependencies import get_db
from app.models import Recipe, RecipeIngredient
from app.repositories.recipe_repository import RecipeRepository
from app.schemas.recipe import (
    CuisineListResponse, RecipeDetail, RecipePage, RecipeRecommendation, RecipeRecommendationRequest,
    RecipeRecommendationResponse, RecipeSearchItem, RecipeSearchResponse, RecipeSummary,
)
from app.services.recipe_recommendation import RecipeRecommendationService, SUPPORTED_DIETARY_FILTERS
from app.models import GeneratedRecipe
from app.schemas.generation import GenerationPreview, GenerationRequest, GeneratedRecipeResponse, RefineRequest
from app.services.recipe_generation_service import RecipeGenerationService
from app.ai.providers.base import GenerationOutputError, ProviderError
from app.ai.generation.recipe_validator import RecipeValidationError

router = APIRouter(tags=["recipes"])


@router.post("/generate/preview", response_model=GenerationPreview)
def preview_generation(payload: GenerationRequest, db: Session = Depends(get_db)) -> GenerationPreview:
    try:
        return GenerationPreview.model_validate(RecipeGenerationService(db).preview(payload))
    except RecipeValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/generate", response_model=GeneratedRecipeResponse)
async def generate_recipe(payload: GenerationRequest, db: Session = Depends(get_db)) -> GeneratedRecipeResponse:
    try:
        return await RecipeGenerationService(db).generate(payload)
    except ProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except GenerationOutputError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except RecipeValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/generate/refine", response_model=GeneratedRecipeResponse)
async def refine_recipe(payload: RefineRequest, db: Session = Depends(get_db)) -> GeneratedRecipeResponse:
    try:
        return await RecipeGenerationService(db).refine(payload.generation_id, payload.instructions)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except GenerationOutputError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except RecipeValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/generated/{generation_id}", response_model=GeneratedRecipeResponse)
def get_generated_recipe(generation_id: UUID, db: Session = Depends(get_db)) -> GeneratedRecipeResponse:
    record = db.get(GeneratedRecipe, generation_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Generated recipe not found")
    return GeneratedRecipeResponse.model_validate(record.recipe_data)


@router.get("", response_model=RecipePage)
def list_recipes(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    ingredient_ids: Optional[list[int]] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    cuisine: Optional[str] = Query(default=None, max_length=80),
    meal_type: Optional[str] = Query(default=None, max_length=80),
    difficulty: Optional[str] = Query(default=None, max_length=40),
    max_preparation_time: Optional[int] = Query(default=None, ge=0, le=1440),
    db: Session = Depends(get_db),
) -> RecipePage:
    statement = select(Recipe).options(selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient))
    if ingredient_ids:
        statement = statement.join(RecipeIngredient).where(RecipeIngredient.ingredient_id.in_(ingredient_ids)).distinct()
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        statement = statement.where(Recipe.name.ilike(f"%{escaped}%", escape="\\"))
    if cuisine and cuisine.strip() and cuisine.strip().casefold() not in {"any", "any cuisine"}:
        statement = statement.where(func.lower(func.trim(Recipe.cuisine)) == cuisine.strip().casefold())
    if meal_type:
        statement = statement.where(func.lower(Recipe.meal_type) == meal_type.strip().lower())
    if difficulty:
        statement = statement.where(func.lower(Recipe.difficulty) == difficulty.strip().lower())
    if max_preparation_time is not None:
        statement = statement.where(Recipe.preparation_time.is_not(None), Recipe.preparation_time <= max_preparation_time)
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    recipes = list(db.scalars(statement.order_by(Recipe.name).offset(skip).limit(limit)).all())
    return RecipePage(items=[RecipeSummary.model_validate(recipe) for recipe in recipes], skip=skip, limit=limit, total=total)


@router.post("/recommend", response_model=RecipeRecommendationResponse)
def recommend_recipes(payload: RecipeRecommendationRequest, db: Session = Depends(get_db)) -> RecipeRecommendationResponse:
    try:
        matches, warnings, semantic_available = RecipeRecommendationService(db).recommend(
            payload.ingredients,
            payload.dietary_preferences,
            payload.allergies,
            payload.cuisine_preference,
            payload.meal_type_preference,
            payload.max_preparation_time,
            payload.limit,
            payload.min_ingredient_coverage,
            payload.include_zero_coverage,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return RecipeRecommendationResponse(
        recommendations=[RecipeRecommendation(
            recipe_id=item.recipe.id,
            recipe_name=item.recipe.name,
            ingredient_coverage=round(item.ingredient_coverage * 100, 2),
            total_required_ingredients=item.total_required_ingredients,
            matched_ingredients=item.matched_ingredients,
            missing_ingredients=item.missing_ingredients,
            optional_missing_ingredients=item.optional_missing_ingredients,
            ranking_score=round(item.ranking_score, 4),
            semantic_similarity=round(item.semantic_similarity, 4) if item.semantic_similarity is not None else None,
            recommendation_reason=item.recommendation_reason,
            ranking_explanation=item.ranking_explanation,
            preparation_time=item.recipe.preparation_time,
            cuisine=item.recipe.cuisine,
            dietary_tags={tag: item.recipe.dietary_tags.get(tag) for tag in sorted(SUPPORTED_DIETARY_FILTERS)},
        ) for item in matches],
        semantic_available=semantic_available,
        warnings=warnings,
    )


@router.get("/cuisines", response_model=CuisineListResponse)
def list_cuisines(db: Session = Depends(get_db)) -> CuisineListResponse:
    values = db.scalars(
        select(Recipe.cuisine)
        .where(Recipe.cuisine.is_not(None), func.trim(Recipe.cuisine) != "")
        .distinct()
    ).all()
    by_normalized_name: dict[str, str] = {}
    for value in sorted(values, key=lambda item: (item.strip().casefold(), item.strip())):
        by_normalized_name.setdefault(value.strip().casefold(), value.strip())
    return CuisineListResponse(cuisines=sorted(by_normalized_name.values(), key=str.casefold))


@router.get("/search", response_model=RecipeSearchResponse)
def search_recipes(
    q: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=20, ge=1, le=100),
    cuisine: Optional[str] = Query(default=None, max_length=80),
    db: Session = Depends(get_db),
) -> RecipeSearchResponse:
    cuisine_filter = cuisine.strip() if cuisine and cuisine.strip() else None
    if cuisine_filter and cuisine_filter.casefold() in {"any", "any cuisine"}:
        cuisine_filter = None
    try:
        results = semantic_search(db, q.strip(), limit, cuisine=cuisine_filter)
        if results:
            return RecipeSearchResponse(query=q, mode="semantic", results=[
                RecipeSearchItem(recipe=RecipeSummary.model_validate(recipe), similarity=round(score, 4))
                for recipe, score in results
            ])
    except EmbeddingUnavailable:
        pass
    escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    statement = select(Recipe).where(
        Recipe.name.ilike(pattern, escape="\\") | Recipe.description.ilike(pattern, escape="\\")
    )
    if cuisine_filter:
        statement = statement.where(func.lower(func.trim(Recipe.cuisine)) == cuisine_filter.casefold())
    statement = statement.order_by(Recipe.name).limit(limit)
    recipes = list(db.scalars(statement).all())
    return RecipeSearchResponse(
        query=q,
        mode="lexical_fallback",
        results=[RecipeSearchItem(recipe=RecipeSummary.model_validate(recipe)) for recipe in recipes],
        warning="Semantic vectors are unavailable; returned literal name/description matches.",
    )


@router.get("/{recipe_id}", response_model=RecipeDetail)
def get_recipe(recipe_id: UUID, db: Session = Depends(get_db)) -> RecipeDetail:
    recipe = RecipeRepository.get_by_id(db, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    return RecipeDetail.model_validate(recipe)
