from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class BoundingBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float


class YoloDetection(BaseModel):
    class_name: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: BoundingBox


class YoloResult(BaseModel):
    available: bool
    model_name: Optional[str] = None
    model_version: Optional[str] = None
    detections: list[YoloDetection] = Field(default_factory=list)
    warning: Optional[str] = None
