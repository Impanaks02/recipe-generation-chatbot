from __future__ import annotations

from typing import Optional

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.i18n import get_language
from app.services.localization import localize_recipe_model, recipe_name
from app.core.rate_limit import enforce_generation_rate_limit
from app.data_ingestion.embedding_service import semantic_search
from app.data_ingestion.embeddings import EmbeddingUnavailable
from app.database.dependencies import get_db
from app.models import Recipe, RecipeIngredient, User
from app.repositories.recipe_repository import RecipeRepository
from app.schemas.recipe import (
    CuisineListResponse, RecipeDetail, RecipePage, RecipeRecommendation, RecipeRecommendationRequest,
    RecipeRecommendationResponse, RecipeSearchItem, RecipeSearchResponse, RecipeSummary,
)
from app.services.recipe_recommendation import RecipeRecommendationService, SUPPORTED_DIETARY_FILTERS
from app.models import GeneratedRecipe
from app.schemas.generation import (
    GeneratedRecipeResponse, GeneratedRecipeSummary, GenerationHistoryPage, GenerationPreview, GenerationRequest, RefineRequest,
)
from app.services.recipe_generation_service import RecipeGenerationService
from app.services.generated_translation import localized_recipe_data
from app.ai.providers.base import GenerationOutputError, ProviderError
from app.ai.generation.recipe_validator import RecipeValidationError

router = APIRouter(tags=["recipes"])


@router.post("/generate/preview", response_model=GenerationPreview)
def preview_generation(payload: GenerationRequest, db: Session = Depends(get_db)) -> GenerationPreview:
    try:
        return GenerationPreview.model_validate(RecipeGenerationService(db).preview(payload))
    except RecipeValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/generate", response_model=GeneratedRecipeResponse, dependencies=[Depends(enforce_generation_rate_limit)])
async def generate_recipe(
    payload: GenerationRequest, db: Session = Depends(get_db), current: Optional[User] = Depends(get_optional_user),
    lang: str = Depends(get_language),
) -> GeneratedRecipeResponse:
    try:
        return await RecipeGenerationService(db, user_id=current.id if current else None).generate(payload, language=lang)
    except ProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except GenerationOutputError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except RecipeValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/generate/refine", response_model=GeneratedRecipeResponse, dependencies=[Depends(enforce_generation_rate_limit)])
async def refine_recipe(
    payload: RefineRequest, db: Session = Depends(get_db), current: Optional[User] = Depends(get_optional_user),
    lang: str = Depends(get_language),
) -> GeneratedRecipeResponse:
    try:
        return await RecipeGenerationService(db, user_id=current.id if current else None).refine(payload.generation_id, payload.instructions, language=lang)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except GenerationOutputError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except RecipeValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _summary(record: GeneratedRecipe, lang: str = "en") -> GeneratedRecipeSummary:
    data = dict(record.recipe_data)
    cached = (record.translations or {}).get(lang) if lang != "en" else None
    if cached:  # only already-translated recipes are shown translated; listing never triggers LLM calls
        data["recipe_name"] = cached.get("recipe_name") or data.get("recipe_name")
        data["description"] = cached.get("description") or data.get("description")
    ingredients = data.get("ingredients") or []
    request_text = (record.request_data or {}).get("additional_instructions") or ""
    return GeneratedRecipeSummary(
        generation_id=record.id, recipe_name=data.get("recipe_name", "Untitled recipe"), description=data.get("description", ""),
        cuisine=data.get("cuisine"), servings=data.get("servings", 0), total_time=data.get("total_time", 0),
        ingredient_names=[str(i.get("normalized_name") or i.get("name")) for i in ingredients if isinstance(i, dict)],
        refined="Refinement:" in request_text, created_at=record.created_at,
    )


@router.get("/generated", response_model=GenerationHistoryPage)
def generation_history(
    limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db), user: User = Depends(get_current_user), lang: str = Depends(get_language),
) -> GenerationHistoryPage:
    """The signed-in user's generated recipes, newest first."""
    mine = GeneratedRecipe.user_id == user.id
    total = db.scalar(select(func.count()).select_from(GeneratedRecipe).where(mine)) or 0
    rows = db.scalars(select(GeneratedRecipe).where(mine).order_by(GeneratedRecipe.created_at.desc()).limit(limit).offset(offset)).all()
    return GenerationHistoryPage(items=[_summary(r, lang) for r in rows], total=total)


@router.get("/generated/{generation_id}", response_model=GeneratedRecipeResponse)
async def get_generated_recipe(
    generation_id: UUID, db: Session = Depends(get_db), current: Optional[User] = Depends(get_optional_user),
    lang: str = Depends(get_language),
) -> GeneratedRecipeResponse:
    record = db.get(GeneratedRecipe, generation_id)
    # Recipes saved to an account are private to it; signed-out ones stay readable by their unguessable id.
    if record is None or (record.user_id is not None and (current is None or record.user_id != current.id)):
        raise HTTPException(status_code=404, detail="Generated recipe not found")
    try:
        return GeneratedRecipeResponse.model_validate(await localized_recipe_data(db, record, lang))
    except ProviderError:  # translation unavailable right now: show the English original rather than failing
        return GeneratedRecipeResponse.model_validate(record.recipe_data)


@router.delete("/generated/{generation_id}", status_code=204)
def delete_generated_recipe(generation_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Response:
    record = db.get(GeneratedRecipe, generation_id)
    if record is None or record.user_id != user.id:
        raise HTTPException(status_code=404, detail="Generated recipe not found")
    db.delete(record)
    db.commit()
    return Response(status_code=204)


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
    lang: str = Depends(get_language),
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
    return RecipePage(items=[localize_recipe_model(RecipeSummary.model_validate(recipe), recipe, lang) for recipe in recipes], skip=skip, limit=limit, total=total)


@router.post("/recommend", response_model=RecipeRecommendationResponse)
def recommend_recipes(payload: RecipeRecommendationRequest, db: Session = Depends(get_db), lang: str = Depends(get_language)) -> RecipeRecommendationResponse:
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
            recipe_name=recipe_name(item.recipe, lang),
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
            image_url=item.recipe.image_url,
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
    lang: str = Depends(get_language),
) -> RecipeSearchResponse:
    cuisine_filter = cuisine.strip() if cuisine and cuisine.strip() else None
    if cuisine_filter and cuisine_filter.casefold() in {"any", "any cuisine"}:
        cuisine_filter = None
    try:
        results = semantic_search(db, q.strip(), limit, cuisine=cuisine_filter)
        if results:
            return RecipeSearchResponse(query=q, mode="semantic", results=[
                RecipeSearchItem(recipe=localize_recipe_model(RecipeSummary.model_validate(recipe), recipe, lang), similarity=round(score, 4))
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
        results=[RecipeSearchItem(recipe=localize_recipe_model(RecipeSummary.model_validate(recipe), recipe, lang)) for recipe in recipes],
        warning="Semantic vectors are unavailable; returned literal name/description matches.",
    )


@router.get("/{recipe_id}", response_model=RecipeDetail)
def get_recipe(recipe_id: UUID, db: Session = Depends(get_db), lang: str = Depends(get_language)) -> RecipeDetail:
    recipe = RecipeRepository.get_by_id(db, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    return localize_recipe_model(RecipeDetail.model_validate(recipe), recipe, lang)
