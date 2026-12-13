"""Display translations for AI-generated recipes.

The recipe is generated and safety-validated in English; this module only adds a translated *view* of it
(cached per language in ``GeneratedRecipe.translations``). Ingredient names come from the catalog translations
when available, so the same ingredient is always named the same way across the app.
"""
from __future__ import annotations

import copy
import logging
from typing import Any

from sqlalchemy.orm import Session

from app.ai.translation import translate_texts
from app.core.i18n import DEFAULT_LANGUAGE
from app.models import GeneratedRecipe, Ingredient

logger = logging.getLogger(__name__)


def apply_translation(data: dict[str, Any], translation: dict[str, Any] | None, language: str) -> dict[str, Any]:
    """Return a copy of ``data`` showing ``translation``; the English fields used by logic are left intact."""
    result = copy.deepcopy(data)
    result["language"] = language if translation else DEFAULT_LANGUAGE
    if not translation:
        return result
    result["recipe_name"] = translation.get("recipe_name") or result.get("recipe_name")
    result["description"] = translation.get("description") or result.get("description")
    for item, label in zip(result.get("ingredients") or [], translation.get("ingredient_names") or []):
        if isinstance(item, dict) and label:
            item["display_name"] = label
    for step, tr in zip(result.get("instructions") or [], translation.get("steps") or []):
        if isinstance(step, dict):
            step["title"] = tr.get("title") or step.get("title")
            step["description"] = tr.get("description") or step.get("description")
    if translation.get("substitutions"):
        result["substitutions"] = translation["substitutions"]
    if translation.get("cooking_tips"):
        result["cooking_tips"] = translation["cooking_tips"]
    return result


async def build_translation(db: Session, data: dict[str, Any], language: str) -> dict[str, Any]:
    ingredients = [i for i in (data.get("ingredients") or []) if isinstance(i, dict)]
    steps = data.get("instructions") or []
    catalog = {i.canonical_name: i for i in db.query(Ingredient).filter(
        Ingredient.canonical_name.in_([str(i.get("normalized_name")) for i in ingredients if i.get("normalized_name")])
    ).all()}

    names: list[str | None] = []
    llm_names: list[str] = []
    for item in ingredients:
        known = catalog.get(str(item.get("normalized_name")))
        label = (known.translations or {}).get(language) if known else None
        names.append(label)
        if not label:
            llm_names.append(str(item.get("name", "")))

    subs = [str(x) for x in data.get("substitutions") or []]
    tips = [str(x) for x in data.get("cooking_tips") or []]
    texts = [str(data.get("recipe_name", "")), str(data.get("description", "")), *llm_names,
             *[str(s.get("title", "")) for s in steps], *[str(s.get("description", "")) for s in steps], *subs, *tips]
    out = await translate_texts(texts, language)

    cursor = 2
    llm_out = iter(out[cursor:cursor + len(llm_names)])
    cursor += len(llm_names)
    ingredient_names = [label or next(llm_out) for label in names]
    titles = out[cursor:cursor + len(steps)]
    cursor += len(steps)
    descriptions = out[cursor:cursor + len(steps)]
    cursor += len(steps)
    return {
        "recipe_name": out[0], "description": out[1], "ingredient_names": ingredient_names,
        "steps": [{"title": t, "description": d} for t, d in zip(titles, descriptions)],
        "substitutions": out[cursor:cursor + len(subs)], "cooking_tips": out[cursor + len(subs):],
    }


async def localized_recipe_data(db: Session, record: GeneratedRecipe, language: str) -> dict[str, Any]:
    """The recipe in ``language``: cached translation if present, else translate once and cache."""
    if language == DEFAULT_LANGUAGE:
        return apply_translation(record.recipe_data, None, DEFAULT_LANGUAGE)
    cached = (record.translations or {}).get(language)
    if cached is None:
        cached = await build_translation(db, record.recipe_data, language)
        record.translations = {**(record.translations or {}), language: cached}
        db.commit()
    return apply_translation(record.recipe_data, cached, language)
