from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ImageUploadResponse(BaseModel):
    image_id: UUID
    filename: str
    original_width: int
    original_height: int
    processed_width: int
    processed_height: int
    format: str = "JPEG"
    status: str = "uploaded"


class DetectionRequest(BaseModel):
    image_id: UUID
    user_id: Optional[UUID] = None


class BoundingBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float


class VisionIngredient(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    visual_description: str = Field(default="", max_length=500)
    confidence: float = Field(ge=0.0, le=1.0)
    requires_confirmation: bool = True


class VisionAnalysis(BaseModel):
    ingredients: list[VisionIngredient] = Field(default_factory=list)
    unknown_objects: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class IngredientPrediction(BaseModel):
    original_name: str
    canonical_name: Optional[str] = None
    ingredient_id: Optional[int] = None
    visual_description: str = ""
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    confidence_kind: str = "model_reported_not_calibrated"
    requires_confirmation: bool = True
    unresolved: bool = False
    source: str
    bounding_box: Optional[BoundingBox] = None
    count: int = Field(default=1, ge=1, description="How many detections were merged into this entry")


class DetectionResponse(BaseModel):
    detection_id: UUID
    image_id: UUID
    status: str = "requires_confirmation"
    detection_method: str
    provider: Optional[str] = None
    model_name: Optional[str] = None
    yolo_available: bool
    vlm_used: bool
    ingredients: list[IngredientPrediction]
    unknown_objects: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ConfirmIngredientsRequest(BaseModel):
    detection_id: UUID
    ingredient_ids: list[int] = Field(max_length=100)
    user_id: Optional[UUID] = None


class ConfirmedIngredient(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ingredient_id: int
    canonical_name: str
    category: str


class ConfirmIngredientsResponse(BaseModel):
    detection_id: UUID
    status: str = "confirmed"
    confirmed_ingredients: list[ConfirmedIngredient]
    inventory_updated: bool
    message: str


class DetectionRecordResponse(BaseModel):
    detection_id: UUID
    image_id: Optional[UUID] = None
    status: str
    detection_method: str
    model_name: Optional[str] = None
    raw_predictions: dict[str, object]
    normalized_predictions: dict[str, object]
    confirmed_ingredients: list[dict[str, object]]
    confidence_metadata: dict[str, object]
    created_at: datetime
