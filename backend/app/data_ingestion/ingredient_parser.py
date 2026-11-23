from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Any

from app.data_ingestion.base import ParsedIngredient

_FRACTIONS = {"½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅛": "1/8"}
_QUANTITY = re.compile(r"^\s*(?P<whole>\d+\s+)?(?P<num>\d+\s*/\s*\d+|\d+(?:\.\d+)?)\s*(?P<rest>.*)$")
_UNIT_MAP = {
    "tsp": "teaspoon", "teaspoon": "teaspoon", "teaspoons": "teaspoon",
    "tbsp": "tablespoon", "tablespoon": "tablespoon", "tablespoons": "tablespoon",
    "g": "g", "gram": "g", "grams": "g", "kg": "kg", "ml": "ml", "milliliter": "ml",
    "milliliters": "ml", "l": "l", "liter": "l", "liters": "l", "oz": "oz", "ounce": "oz",
    "ounces": "oz", "lb": "lb", "pound": "lb", "pounds": "lb", "cup": "cup", "cups": "cup",
    "clove": "clove", "cloves": "clove", "can": "can", "cans": "can", "package": "package",
    "packages": "package", "piece": "piece", "pieces": "piece", "slice": "slice", "slices": "slice",
    "head": "head", "heads": "head", "bunch": "bunch", "bunches": "bunch", "stalk": "stalk",
    "stalks": "stalk", "sprig": "sprig", "sprigs": "sprig", "pinch": "pinch", "dash": "dash",
}
_SIZE = {"small", "medium", "large", "extra-large", "extra large"}


def parse_ingredient(value: Any) -> ParsedIngredient:
    if isinstance(value, dict):
        name = str(value.get("name") or value.get("ingredient") or value.get("text") or "").strip()
        description = str(value.get("original_description") or value.get("description") or name).strip()
        parsed = _parse_text(description)
        explicit_quantity = value.get("quantity")
        quantity = parsed.quantity
        if explicit_quantity is not None:
            try:
                quantity = Decimal(str(explicit_quantity))
            except InvalidOperation:
                pass
        return ParsedIngredient(
            original_description=description,
            parsed_name=name or parsed.parsed_name,
            quantity=quantity,
            unit=str(value.get("unit") or parsed.unit or "").strip() or None,
            preparation_note=str(value.get("preparation") or value.get("preparation_note") or parsed.preparation_note or "").strip() or None,
            is_optional=bool(value.get("optional", value.get("is_optional", parsed.is_optional))),
        )
    return _parse_text(str(value or ""))


def _parse_text(raw: str) -> ParsedIngredient:
    original = raw.strip()
    if not original:
        return ParsedIngredient(original_description=raw, parsed_name="")
    text = original
    optional = bool(re.search(r"\boptional\b", text, flags=re.I))
    text = re.sub(r"\(?\s*optional\s*\)?", "", text, flags=re.I).strip()
    for glyph, value in _FRACTIONS.items():
        text = text.replace(glyph, " " + value + " ")
    prep = None
    if "," in text:
        text, prep = text.split(",", 1)
        prep = prep.strip(" .;") or None
    quantity = None
    unit = None
    size = None
    match = _QUANTITY.match(text)
    if match:
        try:
            fraction = Fraction(match.group("num").replace(" ", ""))
            whole = Fraction(match.group("whole").strip()) if match.group("whole") else Fraction(0)
            quantity = Decimal(whole.numerator * fraction.denominator + fraction.numerator) / Decimal(fraction.denominator)
        except (ZeroDivisionError, ValueError):
            try:
                quantity = Decimal(match.group("num"))
            except InvalidOperation:
                quantity = None
        rest = match.group("rest").strip()
        first, _, tail = rest.partition(" ")
        normalized_unit = _UNIT_MAP.get(first.lower().rstrip("."))
        if normalized_unit:
            unit, text = normalized_unit, tail.strip()
        elif first.lower() in _SIZE:
            size, text = first.lower(), tail.strip()
            unit_token, _, ingredient_tail = text.partition(" ")
            size_unit = _UNIT_MAP.get(unit_token.lower().rstrip("."))
            if size_unit:
                unit, text = size_unit, ingredient_tail.strip()
        else:
            text = rest
    prep_prefix = re.match(r"^(cooked|boiled|roasted|steamed|chopped|minced|diced|cubed|sliced|grated|crushed|fresh)\s+(.+)$", text, flags=re.I)
    if prep_prefix:
        prefix_note, text = prep_prefix.group(1).lower(), prep_prefix.group(2)
        prep = ", ".join(part for part in (prefix_note, prep) if part)
    name = re.sub(r"\s+", " ", text).strip(" .;:")
    if size:
        prep = ", ".join(part for part in (size, prep) if part)
    return ParsedIngredient(original, name, quantity, unit, prep, optional)
