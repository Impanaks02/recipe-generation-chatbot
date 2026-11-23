from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.data_ingestion.embedding_service import semantic_search
from app.data_ingestion.embeddings import EmbeddingUnavailable
from app.models import Ingredient, IngredientAlias, Recipe, RecipeIngredient, UnmatchedRecipeIngredient
from app.services.ingredient_normalizer import IngredientNormalizer


@dataclass(frozen=True)
class RecipeMatch:
    recipe: Recipe
    ingredient_coverage: float
    total_required_ingredients: int
    matched_ingredients: list[str]
    missing_ingredients: list[str]
    optional_missing_ingredients: list[str]
    semantic_similarity: Optional[float]
    preference_match: Optional[float]
    preparation_time_suitability: Optional[float]
    ranking_score: float
    recommendation_reason: str
    ranking_explanation: str


SUPPORTED_DIETARY_FILTERS = {
    "vegetarian", "vegan", "gluten_free", "dairy_free", "egg_free", "high_protein", "low_carb",
}


class RecipeRecommendationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.normalizer = IngredientNormalizer(db)

    def _recipes(self) -> list[Recipe]:
        statement = select(Recipe).options(
            selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient),
            selectinload(Recipe.steps),
            selectinload(Recipe.unmatched_ingredients),
        ).order_by(Recipe.name)
        return list(self.db.scalars(statement).all())

    def _allergen_ids(self, names: list[str]) -> set[int]:
        ids = set()
        for name in names:
            normalized = self.normalizer.normalize(name)
            if normalized.ingredient_id is not None:
                ids.add(normalized.ingredient_id)
        return ids

    def recommend(
        self,
        ingredient_names: list[str],
        dietary_preferences: list[str] | None = None,
        allergies: list[str] | None = None,
        cuisine_preference: str | None = None,
        meal_type_preference: str | None = None,
        max_preparation_time: int | None = None,
        limit: int = 10,
        min_ingredient_coverage: float | None = None,
        include_zero_coverage: bool = False,
    ) -> tuple[list[RecipeMatch], list[str], bool]:
        normalized_names = [self.normalizer.normalize(name) for name in ingredient_names]
        available_ids = {item.ingredient_id for item in normalized_names if item.ingredient_id is not None}
        if not available_ids:
            raise ValueError("No provided ingredient matched the canonical ingredient catalog")
        dietary = [item.strip().lower().replace("-", "_") for item in (dietary_preferences or [])]
        unsupported = sorted(set(dietary) - SUPPORTED_DIETARY_FILTERS)
        if unsupported:
            raise ValueError("Unsupported dietary filters: " + ", ".join(unsupported))
        minimum_coverage = (
            settings.RECOMMENDATION_MIN_INGREDIENT_COVERAGE
            if min_ingredient_coverage is None
            else min_ingredient_coverage
        )
        if not 0 <= minimum_coverage <= 1:
            raise ValueError("Minimum ingredient coverage must be between 0 and 1")
        requested_cuisine = (cuisine_preference or "").strip()
        if requested_cuisine.casefold() in {"any", "any cuisine"}:
            requested_cuisine = ""
        allergy_values = allergies or []
        allergy_ids = self._allergen_ids(allergy_values)
        unresolved_allergy = any(self.normalizer.normalize(name).unresolved for name in allergy_values)
        recipes = self._recipes()
        if requested_cuisine:
            recipes = [
                recipe for recipe in recipes
                if recipe.cuisine is not None and recipe.cuisine.strip().casefold() == requested_cuisine.casefold()
            ]
            if not recipes:
                return [], [f"No recipes are available for cuisine '{requested_cuisine}'."], False
        semantic_scores: dict[object, float] = {}
        warnings: list[str] = []
        unresolved_available = sorted({item.normalized_name for item in normalized_names if item.unresolved})
        if unresolved_available:
            warnings.append("Unmatched available ingredient names were ignored: " + ", ".join(unresolved_available))
        semantic_available = False
        if unresolved_allergy:
            warnings.append("At least one allergy could not be matched to the ingredient catalog; no recipes are treated as safe.")
        semantic_query = "Ingredients: " + ", ".join(sorted({item.canonical_name for item in normalized_names if item.canonical_name}))
        try:
            semantic_results = semantic_search(
                self.db, semantic_query, limit=max(len(recipes), limit), cuisine=requested_cuisine or None
            )
            semantic_scores = {recipe.id: score for recipe, score in semantic_results}
            semantic_available = bool(semantic_scores)
            if not semantic_available:
                warnings.append("No recipe embeddings are available for semantic ranking; ingredient matching is active.")
        except EmbeddingUnavailable:
            warnings.append("Semantic ranking is unavailable; ingredient matching is active.")

        candidates: list[RecipeMatch] = []
        unknown_diet_exclusions = 0
        known_diet_violations = 0
        zero_coverage_exclusions = 0
        minimum_coverage_exclusions = 0
        for recipe in recipes:
            if unresolved_allergy:
                continue
            dietary_values = [recipe.dietary_tags.get(tag) for tag in dietary]
            if dietary and any(value is not True for value in dietary_values):
                if any(value is False for value in dietary_values):
                    known_diet_violations += 1
                if any(value is None for value in dietary_values):
                    unknown_diet_exclusions += 1
                continue  # Only explicit compatible values pass a hard filter.
            if max_preparation_time is not None and (
                recipe.preparation_time is None or recipe.preparation_time > max_preparation_time
            ):
                continue
            required_ids = {item.ingredient_id for item in recipe.ingredients if not item.is_optional}
            optional_ids = {item.ingredient_id for item in recipe.ingredients if item.is_optional}
            matched_ids = required_ids & available_ids
            missing_ids = required_ids - available_ids
            optional_missing_ids = optional_ids - available_ids
            pending_reviews = [item for item in recipe.unmatched_ingredients if item.review_status == "pending"]
            for unmatched in pending_reviews:
                token = -(unmatched.id + 1)
                if unmatched.is_optional:
                    optional_missing_ids.add(token)
                else:
                    missing_ids.add(token)
            if allergy_ids and pending_reviews:
                continue  # Unknown recipe ingredients cannot be treated as allergen-safe.
            if allergy_ids and any(item.ingredient_id in allergy_ids for item in recipe.ingredients):
                continue
            total_required = len(required_ids) + sum(not item.is_optional for item in pending_reviews)
            if total_required == 0:
                continue
            coverage = len(matched_ids) / total_required
            if coverage == 0 and not include_zero_coverage:
                zero_coverage_exclusions += 1
                continue
            if coverage < minimum_coverage and not (coverage == 0 and include_zero_coverage):
                minimum_coverage_exclusions += 1
                continue
            ingredient_by_id = {item.ingredient_id: item.ingredient.canonical_name for item in recipe.ingredients}
            matched = sorted(ingredient_by_id[item] for item in matched_ids)
            missing = sorted([ingredient_by_id[item] for item in missing_ids if item in ingredient_by_id] + [item.parsed_name for item in pending_reviews if not item.is_optional])
            optional_missing = sorted([ingredient_by_id[item] for item in optional_missing_ids if item in ingredient_by_id] + [item.parsed_name for item in pending_reviews if item.is_optional])

            preference_values = []
            if meal_type_preference:
                preference_values.append(float((recipe.meal_type or "").casefold() == meal_type_preference.casefold()))
            preference_score = sum(preference_values) / len(preference_values) if preference_values else None
            # Score time only when the user supplied a prep-time preference; do not
            # invent a universal "quick recipe" cutoff for otherwise unranked data.
            time_score = (
                1.0 - recipe.preparation_time / max_preparation_time
                if max_preparation_time is not None and recipe.preparation_time is not None
                else None
            )
            semantic_score = semantic_scores.get(recipe.id)
            components = [(coverage, settings.RECOMMENDATION_COVERAGE_WEIGHT)]
            if semantic_score is not None:
                components.append((semantic_score, settings.RECOMMENDATION_SEMANTIC_WEIGHT))
            if preference_score is not None:
                components.append((preference_score, settings.RECOMMENDATION_PREFERENCE_WEIGHT))
            if time_score is not None:
                components.append((time_score, settings.RECOMMENDATION_TIME_WEIGHT))
            weight_sum = sum(weight for _, weight in components)
            ranking_score = sum(value * weight for value, weight in components) / weight_sum if weight_sum else coverage
            has_text = ", ".join(matched) if matched else "none of your provided ingredients"
            missing_text = ", ".join(missing) if missing else "no other required ingredients"
            reason = f"You have {has_text}; this recipe needs {missing_text}."
            if optional_missing:
                reason += " Optional: " + ", ".join(optional_missing) + "."
            score_parts = [f"ingredient coverage {coverage:.0%} (weight {settings.RECOMMENDATION_COVERAGE_WEIGHT:g})"]
            if semantic_score is not None:
                score_parts.append(f"semantic similarity {semantic_score:.3f} (weight {settings.RECOMMENDATION_SEMANTIC_WEIGHT:g})")
            if preference_score is not None:
                score_parts.append(f"preference match {preference_score:.0%} (weight {settings.RECOMMENDATION_PREFERENCE_WEIGHT:g})")
            if time_score is not None:
                score_parts.append(f"prep-time suitability {time_score:.0%} (weight {settings.RECOMMENDATION_TIME_WEIGHT:g})")
            ranking_explanation = (
                f"Sorted first by ingredient coverage ({coverage:.0%}), then by matched required ingredient count "
                f"({len(matched_ids)}), then by weighted score ({ranking_score:.3f}). Score components: "
                + "; ".join(score_parts)
                + "."
            )
            candidates.append(RecipeMatch(recipe, coverage, total_required, matched, missing, optional_missing,
                                          semantic_score, preference_score, time_score, ranking_score, reason,
                                          ranking_explanation))
        if dietary and unknown_diet_exclusions:
            warnings.append(
                f"{unknown_diet_exclusions} recipe(s) were excluded because dietary compatibility is unknown "
                "for at least one selected filter."
            )
        if dietary and known_diet_violations:
            warnings.append(
                f"{known_diet_violations} recipe(s) were excluded because they are marked incompatible "
                "with at least one selected dietary filter."
            )
        if zero_coverage_exclusions:
            warnings.append(
                f"{zero_coverage_exclusions} recipe(s) with zero matched required ingredients were excluded. "
                "Set include_zero_coverage=true to include them."
            )
        if minimum_coverage_exclusions:
            warnings.append(
                f"{minimum_coverage_exclusions} recipe(s) were below the minimum ingredient coverage "
                f"threshold of {minimum_coverage:.0%}."
            )
        candidates.sort(key=lambda item: (
            -item.ingredient_coverage,
            -len(item.matched_ingredients),
            -item.ranking_score,
            len(item.missing_ingredients),
            item.recipe.name.casefold(),
        ))
        return candidates[:limit], warnings, semantic_available
