from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.i18n import get_language
from app.services.localization import ingredient_label
from app.database.dependencies import get_db
from app.data.masala_blends import DIY_BLENDS
from app.models import Ingredient, Substitution
from app.services.ingredient_normalizer import IngredientNormalizer
from app.repositories.ingredient_repository import IngredientRepository
from app.schemas.ingredient import BlendComponent, DiyBlend, IngredientDetail, IngredientSummary, SubstituteOption, SubstitutionResponse

router = APIRouter(tags=["ingredients"])


@router.get("", response_model=list[IngredientSummary])
def list_ingredients(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[Ingredient]:
    return IngredientRepository.list(db, skip=skip, limit=limit)


def _csv(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


@router.get("/substitutions", response_model=SubstitutionResponse)
def get_substitutions(
    names: str = Query(min_length=1, max_length=2000, description="Comma-separated ingredients that are missing"),
    have: str = Query(default="", max_length=2000, description="Comma-separated ingredients the user already has"),
    exclude: str = Query(default="", max_length=2000, description="Comma-separated ingredients to never suggest (e.g. allergies)"),
    db: Session = Depends(get_db),
    lang: str = Depends(get_language),
) -> SubstitutionResponse:
    """Suggested replacements for missing ingredients, ones the user already has first."""
    normalizer = IngredientNormalizer(db)

    def ids(values: list[str]) -> set[int]:
        found = (normalizer.normalize(v) for v in values[:100])
        return {n.ingredient_id for n in found if n.ingredient_id is not None}

    have_ids, excluded_ids = ids(_csv(have)), ids(_csv(exclude))
    result: dict[str, list[SubstituteOption]] = {}
    blends: dict[str, DiyBlend] = {}
    unresolved: list[str] = []
    for raw in _csv(names)[:50]:
        match = normalizer.normalize(raw)
        if match.ingredient_id is None or match.canonical_name is None:
            unresolved.append(raw)
            continue
        rows = db.scalars(
            select(Substitution).options(selectinload(Substitution.substitute))
            .where(Substitution.ingredient_id == match.ingredient_id)
        ).all()
        options = [
            SubstituteOption(
                name=ingredient_label(r.substitute, lang),
                ratio=float(r.substitution_ratio) if r.substitution_ratio is not None else None,
                role=r.culinary_role, notes=(r.notes_translations or {}).get(lang) or r.compatibility_notes,
                vegan=r.dietary_tags.get("vegan"), dairy_free=r.dietary_tags.get("dairy_free"),
                verified=r.is_verified, available=r.substitute_id in have_ids,
            )
            for r in rows if r.substitute_id not in excluded_ids
        ]
        options.sort(key=lambda o: (not o.available, o.name))
        result[raw] = options
        blend = DIY_BLENDS.get(match.canonical_name)
        if blend is not None:
            components = []
            for component, teaspoons in blend["components"]:
                component_id = normalizer.normalize(component).ingredient_id
                components.append((component, teaspoons, component_id))
            if not any(cid in excluded_ids for _, _, cid in components):  # never suggest a blend containing an allergen
                parts = [BlendComponent(name=n, teaspoons=t, available=cid in have_ids) for n, t, cid in components]
                blends[raw] = DiyBlend(makes=blend["makes"], method=blend["method"], components=parts, available_count=sum(p.available for p in parts))
    return SubstitutionResponse(substitutions=result, diy_blends=blends, unresolved=unresolved)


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
