"""Display-time localisation of catalog content. English columns remain the source of truth for all logic."""
from __future__ import annotations

from typing import Any

from app.core.i18n import DEFAULT_LANGUAGE
from app.models import Ingredient, Recipe


def ingredient_label(ingredient: Ingredient | None, lang: str, fallback: str = "") -> str:
    if ingredient is None:
        return fallback
    if lang != DEFAULT_LANGUAGE:
        translated = (ingredient.translations or {}).get(lang)
        if translated:
            return translated
    return ingredient.canonical_name


def recipe_name(recipe: Recipe, lang: str) -> str:
    if lang != DEFAULT_LANGUAGE:
        translated = ((recipe.translations or {}).get(lang) or {}).get("name")
        if translated:
            return translated
    return recipe.name


def localize_recipe_model(model: Any, recipe: Recipe, lang: str) -> Any:
    """Replace name/description (and, for details, steps and ingredient names) on a RecipeSummary/RecipeDetail."""
    if lang == DEFAULT_LANGUAGE:
        return model
    data = (recipe.translations or {}).get(lang) or {}
    if data.get("name"):
        model.name = data["name"]
    if data.get("description") and getattr(model, "description", None):
        model.description = data["description"]
    steps = getattr(model, "steps", None)
    if steps and isinstance(data.get("steps"), list) and len(data["steps"]) == len(steps):
        for step, text in zip(steps, data["steps"]):
            step.instruction = text
    ingredients = getattr(model, "ingredients", None)
    if ingredients and len(ingredients) == len(recipe.ingredients):
        for item, source in zip(ingredients, recipe.ingredients):
            item.ingredient_name = ingredient_label(source.ingredient, lang, item.ingredient_name)
    return model
