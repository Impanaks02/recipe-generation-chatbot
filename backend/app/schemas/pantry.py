from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PantryItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    quantity: Optional[float] = Field(default=None, ge=0, le=1_000_000)
    unit: Optional[str] = Field(default=None, max_length=40)
    expiry_date: Optional[date] = None

    @field_validator("name")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Name must not be blank")
        return value.strip()

    @field_validator("unit")
    @classmethod
    def clean_unit(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() or None if value else None


class PantryItemUpdate(BaseModel):
    """Only fields present in the request are changed; send null to clear one."""

    quantity: Optional[float] = Field(default=None, ge=0, le=1_000_000)
    unit: Optional[str] = Field(default=None, max_length=40)
    expiry_date: Optional[date] = None


class PantryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ingredient_id: int
    name: str
    category: str
    quantity: Optional[float]
    unit: Optional[str]
    expiry_date: Optional[date]
    source: str
    days_until_expiry: Optional[int] = None
