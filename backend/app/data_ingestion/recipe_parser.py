from __future__ import annotations

import ast
import json
from typing import Any

from app.data_ingestion.base import RecipeRecord
from app.data_ingestion.ingredient_parser import parse_ingredient


def _ingredient_values(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return list(value.values())
    if not isinstance(value, str) or not value.strip():
        return []
    raw = value.strip()
    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(raw)
            if isinstance(parsed, (list, dict)):
                return list(parsed.values()) if isinstance(parsed, dict) else parsed
        except (ValueError, SyntaxError, json.JSONDecodeError):
            pass
    return [part.strip() for part in raw.split("|") if part.strip()] if "|" in raw else [part.strip() for part in raw.splitlines() if part.strip()]


def _instructions(value: Any) -> list[str]:
    if isinstance(value, str) and value.strip().startswith(("[", "{")):
        for parser in (json.loads, ast.literal_eval):
            try:
                parsed = parser(value)
                if isinstance(parsed, (list, dict)):
                    value = parsed
                    break
            except (ValueError, SyntaxError, json.JSONDecodeError):
                pass
    if isinstance(value, list):
        return [str(item.get("text") or item.get("instruction") or "").strip() if isinstance(item, dict) else str(item).strip() for item in value]
    if isinstance(value, dict):
        return [str(item).strip() for item in value.values()]
    return [str(value).strip()] if value and str(value).strip() else []


def _int_or_none(value: Any, field: str) -> int | None:
    if value in (None, ""):
        return None
    parsed = int(float(value))
    if parsed < 0:
        raise ValueError(f"{field} cannot be negative")
    return parsed


def _tags(value: Any) -> dict[str, bool | None]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            value = [part.strip() for part in value.replace(";", ",").split(",") if part.strip()]
    if isinstance(value, list):
        return {str(tag).strip().lower().replace("-", "_"): True for tag in value if str(tag).strip()}
    if isinstance(value, dict):
        result: dict[str, bool | None] = {}
        for key, flag in value.items():
            normalized_key = str(key).strip().lower().replace("-", "_")
            if flag is True or str(flag).lower() in {"true", "1", "yes"}:
                result[normalized_key] = True
            elif flag is False or str(flag).lower() in {"false", "0", "no"}:
                result[normalized_key] = False
            else:
                result[normalized_key] = None
        return result
    return {}


def parse_recipe(row: dict[str, Any], default_source: str | None = None) -> RecipeRecord:
    name = str(row.get("name") or row.get("title") or row.get("recipe_name") or "").strip()
    raw_ingredients = row.get("ingredients") or row.get("ingredient_list") or row.get("NER") or row.get("recipe_ingredients")
    ingredient_values = _ingredient_values(raw_ingredients)
    ingredients = [parsed for value in ingredient_values if (parsed := parse_ingredient(value)).original_description.strip()]
    instructions = _instructions(row.get("instructions") or row.get("directions") or row.get("steps") or row.get("method") or row.get("instruction"))
    description = row.get("description") or row.get("summary")
    return RecipeRecord(
        name=name,
        ingredients=ingredients,
        description=str(description).strip() if description not in (None, "") else None,
        cuisine=str(row.get("cuisine") or "").strip() or None,
        meal_type=str(row.get("meal_type") or row.get("course") or "").strip() or None,
        preparation_time=_int_or_none(row.get("preparation_time", row.get("prep_time", row.get("prep_minutes"))), "preparation_time"),
        cooking_time=_int_or_none(row.get("cooking_time", row.get("cook_time", row.get("cook_minutes"))), "cooking_time"),
        servings=_int_or_none(row.get("servings", row.get("yield")), "servings"),
        difficulty=str(row.get("difficulty") or "").strip() or None,
        instructions=[line for line in instructions if line],
        dietary_tags=_tags(row.get("dietary_tags") or row.get("tags")),
        source=str(row.get("source") or default_source or "Local dataset").strip() or None,
        source_url=str(row.get("source_url") or row.get("url") or "").strip() or None,
        source_identifier=str(row.get("source_identifier") or row.get("external_id") or row.get("id") or "").strip() or None,
        image_url=(str(row.get("image_url") or "").strip() or None)
        if row.get("image_license") and str(row.get("image_license_verified", "")).lower() in {"true", "1", "yes"} else None,
    )
