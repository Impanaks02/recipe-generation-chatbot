from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol


@dataclass(frozen=True)
class ParsedIngredient:
    original_description: str
    parsed_name: str
    quantity: Decimal | None = None
    unit: str | None = None
    preparation_note: str | None = None
    is_optional: bool = False


@dataclass
class RecipeRecord:
    name: str
    ingredients: list[ParsedIngredient]
    description: str | None = None
    cuisine: str | None = None
    meal_type: str | None = None
    preparation_time: int | None = None
    cooking_time: int | None = None
    servings: int | None = None
    difficulty: str | None = None
    instructions: list[str] = field(default_factory=list)
    dietary_tags: dict[str, bool | None] = field(default_factory=dict)
    source: str | None = None
    source_url: str | None = None
    source_identifier: str | None = None
    image_url: str | None = None


class DatasetLoader(Protocol):
    def load(self, path: str) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class ValidationIssue:
    record_number: int
    message: str


@dataclass
class ValidationResult:
    valid_records: list[RecipeRecord] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
