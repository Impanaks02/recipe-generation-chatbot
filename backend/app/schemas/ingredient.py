from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class IngredientSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    canonical_name: str
    category: str
    is_allergen: bool
    translations: dict[str, str] = Field(default_factory=dict)


class IngredientDetail(IngredientSummary):
    description: Optional[str] = None
    aliases: list[str]


class SubstituteOption(BaseModel):
    name: str
    ratio: Optional[float] = None
    role: Optional[str] = None
    notes: Optional[str] = None
    vegan: Optional[bool] = None
    dairy_free: Optional[bool] = None
    verified: bool = False
    available: bool = False  # the user already has this ingredient


class BlendComponent(BaseModel):
    name: str
    teaspoons: float
    available: bool = False


class DiyBlend(BaseModel):
    """How to make a masala from single spices. Approximate, unreviewed home-cook proportions."""

    makes: str
    method: str
    components: list[BlendComponent]
    available_count: int


class SubstitutionResponse(BaseModel):
    substitutions: dict[str, list[SubstituteOption]]
    diy_blends: dict[str, DiyBlend] = {}
    unresolved: list[str] = []
