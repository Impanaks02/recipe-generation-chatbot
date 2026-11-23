from typing import Optional

from pydantic import BaseModel, ConfigDict


class IngredientSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    canonical_name: str
    category: str
    is_allergen: bool


class IngredientDetail(IngredientSummary):
    description: Optional[str] = None
    aliases: list[str]
