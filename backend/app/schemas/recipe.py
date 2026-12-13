from __future__ import annotations

from typing import Optional

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RecipeIngredientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ingredient_id: int
    quantity: Optional[float] = None
    unit: Optional[str] = None
    is_optional: bool
    preparation_note: Optional[str] = None
    ingredient_name: str


class RecipeStepRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    step_number: int
    instruction: str
    duration_minutes: Optional[int] = None


class RecipeSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    description: Optional[str] = None
    cuisine: Optional[str] = None
    meal_type: Optional[str] = None
    cooking_time: Optional[int] = None
    preparation_time: Optional[int] = None
    difficulty: Optional[str] = None
    servings: Optional[int] = None
    dietary_tags: dict[str, object]
    image_url: Optional[str] = None
    source: Optional[str] = None
    source_url: Optional[str] = None


class UnmatchedIngredientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    original_description: str
    parsed_name: str
    is_optional: bool
    review_status: str


class RecipeDetail(RecipeSummary):
    ingredients: list[RecipeIngredientRead]
    steps: list[RecipeStepRead]
    unmatched_ingredients: list[UnmatchedIngredientRead] = Field(default_factory=list)


class RecipePage(BaseModel):
    items: list[RecipeSummary]
    skip: int
    limit: int
    total: int = 0


class CuisineListResponse(BaseModel):
    cuisines: list[str]


class RecipeRecommendationRequest(BaseModel):
    ingredients: list[str] = Field(min_length=1, max_length=100)
    dietary_preferences: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    cuisine_preference: Optional[str] = None
    meal_type_preference: Optional[str] = None
    max_preparation_time: Optional[int] = Field(default=None, ge=1, le=1440)
    min_ingredient_coverage: Optional[float] = Field(default=None, ge=0, le=1)
    include_zero_coverage: bool = False
    limit: int = Field(default=10, ge=1, le=50)


class RecipeRecommendation(BaseModel):
    recipe_id: UUID
    recipe_name: str
    ingredient_coverage: float
    total_required_ingredients: int
    matched_ingredients: list[str]
    missing_ingredients: list[str]
    optional_missing_ingredients: list[str]
    ranking_score: float
    semantic_similarity: Optional[float] = None
    recommendation_reason: str
    ranking_explanation: str
    preparation_time: Optional[int] = None
    cuisine: Optional[str] = None
    image_url: Optional[str] = None
    dietary_tags: dict[str, object]


class RecipeRecommendationResponse(BaseModel):
    recommendations: list[RecipeRecommendation]
    semantic_available: bool
    warnings: list[str] = Field(default_factory=list)


class RecipeSearchItem(BaseModel):
    recipe: RecipeSummary
    similarity: Optional[float] = None


class RecipeSearchResponse(BaseModel):
    query: str
    mode: str
    results: list[RecipeSearchItem]
    warning: Optional[str] = None


class UnmatchedIngredientCorrection(BaseModel):
    ingredient_id: int


class UnmatchedIngredientAdminRead(UnmatchedIngredientRead):
    recipe_id: UUID


class IngestionStatusResponse(BaseModel):
    recipe_count: int
    embedding_count: int
    pending_unmatched_ingredients: int
    recent_runs: list[dict[str, object]]
