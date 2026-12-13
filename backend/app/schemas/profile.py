from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.services.recipe_recommendation import SUPPORTED_DIETARY_FILTERS

MAX_ITEMS = 30


def _clean(values: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for value in values:
        item = " ".join(value.split()).lower()
        if item:
            seen[item[:60]] = None
    return list(seen)[:MAX_ITEMS]


class PreferencesPayload(BaseModel):
    dietary_preferences: list[str] = Field(default_factory=list, max_length=100)
    allergies: list[str] = Field(default_factory=list, max_length=100)
    preferred_cuisines: list[str] = Field(default_factory=list, max_length=100)
    max_cooking_time: Optional[int] = Field(default=None, ge=1, le=1440)
    skill_level: Optional[str] = Field(default=None, pattern="^(beginner|intermediate|advanced)$")
    preferred_servings: Optional[int] = Field(default=None, ge=1, le=20)

    @field_validator("dietary_preferences")
    @classmethod
    def supported_diets(cls, value: list[str]) -> list[str]:
        tags = [item.replace(" ", "_") for item in _clean(value)]
        unsupported = sorted(set(tags) - SUPPORTED_DIETARY_FILTERS)
        if unsupported:
            raise ValueError(f"Unsupported dietary preference(s): {', '.join(unsupported)}")
        return tags

    @field_validator("allergies", "preferred_cuisines")
    @classmethod
    def normalize(cls, value: list[str]) -> list[str]:
        return _clean(value)
