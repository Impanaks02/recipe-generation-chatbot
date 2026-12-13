"""Load the committed translation JSON files (app/data/translations) into the database.

Idempotent. Translated ingredient names are also stored as aliases, so typing "टमाटर" or "tomate" resolves to tomato
exactly like the English name does (exact match only, no fuzzy guessing).
"""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ingredient, IngredientAlias, Recipe, Substitution
from app.services.ingredient_normalizer import IngredientNormalizer

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "translations"


def _load(name: str) -> dict:
    path = DATA_DIR / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def apply_translations(db: Session) -> dict[str, int]:
    counts = {"ingredients": 0, "aliases": 0, "recipes": 0, "substitutions": 0}

    ingredient_data = _load("ingredients.json")
    ingredients = {i.canonical_name: i for i in db.scalars(select(Ingredient)).all()}
    known_aliases = {a.casefold() for a in db.scalars(select(IngredientAlias.alias)).all()} | {n.casefold() for n in ingredients}
    for name, names in ingredient_data.items():
        ingredient = ingredients.get(name)
        if ingredient is None:
            continue
        ingredient.translations = {**(ingredient.translations or {}), **names}
        counts["ingredients"] += 1
        for text in names.values():
            clean = IngredientNormalizer.clean_name(text)
            for form in {clean, IngredientNormalizer.strip_accents(clean)}:
                if form and form.casefold() not in known_aliases and len(form) <= 120:
                    db.add(IngredientAlias(ingredient_id=ingredient.id, alias=form))
                    known_aliases.add(form.casefold())
                    counts["aliases"] += 1

    recipe_data = _load("recipes.json")
    for recipe in db.scalars(select(Recipe)).all():
        if recipe.name in recipe_data:
            recipe.translations = {**(recipe.translations or {}), **recipe_data[recipe.name]}
            counts["recipes"] += 1

    substitution_data = _load("substitutions.json")
    if substitution_data:
        by_id = {i.id: i.canonical_name for i in ingredients.values()}
        for sub in db.scalars(select(Substitution)).all():
            notes = substitution_data.get(f"{by_id.get(sub.ingredient_id)}|{by_id.get(sub.substitute_id)}")
            if notes:
                sub.notes_translations = {**(sub.notes_translations or {}), **notes}
                counts["substitutions"] += 1
    db.commit()
    return counts
