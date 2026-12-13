from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SUPPORTED_DIETS = {"vegetarian", "vegan", "gluten_free", "dairy_free", "egg_free", "high_protein", "low_carb"}


class GenerationRequest(BaseModel):
    ingredients: list[str] = Field(min_length=1, max_length=50)
    cuisine: Optional[str] = Field(default=None, max_length=80)
    dietary_preferences: list[str] = Field(default_factory=list, max_length=7)
    allergies: list[str] = Field(default_factory=list, max_length=30)
    excluded_ingredients: list[str] = Field(default_factory=list, max_length=30)
    max_preparation_time: Optional[int] = Field(default=None, gt=0, le=1440)
    max_cooking_time: Optional[int] = Field(default=None, gt=0, le=1440)
    difficulty: Optional[Literal["easy", "medium", "hard"]] = None
    servings: int = Field(default=2, ge=1, le=20)
    additional_instructions: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("ingredients", "allergies", "excluded_ingredients")
    @classmethod
    def clean_list(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if value.strip()]
        if len(cleaned) != len(values) or any(len(value) > 120 for value in cleaned):
            raise ValueError("Ingredient and allergy names must be non-empty and at most 120 characters")
        return list(dict.fromkeys(cleaned))

    @field_validator("cuisine")
    @classmethod
    def clean_cuisine(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.strip():
            raise ValueError("Cuisine must be non-empty when supplied")
        if value and value.strip().casefold() in {"any", "any cuisine"}:
            return None
        return value.strip() if value else None

    @field_validator("dietary_preferences")
    @classmethod
    def valid_diets(cls, values: list[str]) -> list[str]:
        normalized = list(dict.fromkeys(value.strip().lower() for value in values))
        unsupported = set(normalized) - SUPPORTED_DIETS
        if unsupported:
            raise ValueError(f"Unsupported dietary preferences: {', '.join(sorted(unsupported))}")
        return normalized


class DraftIngredient(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    quantity: Optional[float] = Field(default=None, gt=0, le=10000)
    unit: Optional[str] = Field(default=None, max_length=40)
    optional: bool = False


class DraftStep(BaseModel):
    step: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=1200)
    duration_minutes: Optional[int] = Field(default=None, ge=0, le=1440)


class RecipeDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipe_name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=1000)
    cuisine: Optional[str] = Field(default=None, max_length=80)
    meal_type: Optional[str] = Field(default=None, max_length=80)
    difficulty: Literal["easy", "medium", "hard"]
    servings: int = Field(ge=1, le=20)
    preparation_time: int = Field(ge=0, le=1440)
    cooking_time: int = Field(ge=0, le=1440)
    total_time: int = Field(ge=0, le=2880)
    ingredients: list[DraftIngredient] = Field(min_length=1, max_length=60)
    instructions: list[DraftStep] = Field(min_length=1, max_length=40)
    substitutions: list[str] = Field(default_factory=list, max_length=20)
    cooking_tips: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def consistent_structure(self) -> "RecipeDraft":
        if self.total_time != self.preparation_time + self.cooking_time:
            raise ValueError("total_time must equal preparation_time + cooking_time")
        if sorted(step.step for step in self.instructions) != list(range(1, len(self.instructions) + 1)):
            raise ValueError("Instruction step numbers must be consecutive, starting at 1")
        return self


class GenerationPreview(BaseModel):
    normalized_ingredients: list[dict[str, object]]
    used_rag: bool
    references: list[dict[str, object]]
    warning: Optional[str] = None


class GeneratedRecipeResponse(BaseModel):
    generation_id: UUID
    language: str = "en"  # language of the displayed text; the validated recipe itself is English
    recipe_name: str
    description: str
    cuisine: Optional[str]
    meal_type: Optional[str]
    difficulty: str
    servings: int
    preparation_time: int
    cooking_time: int
    total_time: int
    ingredients: list[dict[str, object]]
    instructions: list[DraftStep]
    dietary_tags: dict[str, Optional[bool]]
    substitutions: list[str]
    cooking_tips: list[str]
    retrieved_recipe_ids: list[UUID]
    generation_metadata: dict[str, object]


class RefineRequest(BaseModel):
    generation_id: UUID
    instructions: str = Field(min_length=1, max_length=1000)


class GeneratedRecipeSummary(BaseModel):
    """One row of a user's generation history."""

    generation_id: UUID
    recipe_name: str
    description: str
    cuisine: Optional[str] = None
    servings: int
    total_time: int
    ingredient_names: list[str]
    refined: bool  # produced by "refine this recipe" rather than a fresh request
    created_at: datetime


class GenerationHistoryPage(BaseModel):
    items: list[GeneratedRecipeSummary]
    total: int
