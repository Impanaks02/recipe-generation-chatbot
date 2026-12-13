from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai.detection.detection_schema import YoloResult
from app.ai.detection.hybrid_detector import run_hybrid
from app.ai.detection.yolo_detector import get_yolo_detector
from app.ai.vision.base import VisionProviderError, VisionProviderUnavailable
from app.ai.vision.vision_factory import get_vision_provider
from app.models import IngredientDetection, UploadedImage, User
from app.schemas.image_schema import DetectionRecordResponse, DetectionResponse, IngredientPrediction, VisionAnalysis
from app.services.image_storage import LocalImageStorage
from app.services.ingredient_normalizer import IngredientNormalizer


def merge_predictions(predictions: list[IngredientPrediction]) -> list[IngredientPrediction]:
    """One entry per ingredient: seven tomato boxes become "tomato x7", and YOLO + vision-LLM sightings are combined."""
    merged: dict[object, IngredientPrediction] = {}
    for item in predictions:
        name = (item.canonical_name or item.original_name).strip().casefold()
        key: object = item.ingredient_id if item.ingredient_id is not None else name
        current = merged.get(key)
        if current is None:
            merged[key] = item.model_copy()
            continue
        if (item.confidence or 0) > (current.confidence or 0):
            top, other = item, current
        else:
            top, other = current, item
        combined = top.model_copy(update={
            "count": current.count + item.count,
            "bounding_box": top.bounding_box or other.bounding_box,
            "visual_description": top.visual_description or other.visual_description,
            "source": top.source if top.source == other.source else "yolo+vlm",
        })
        merged[key] = combined
    return list(merged.values())


class DetectionService:
    def __init__(self, db: Session, storage: LocalImageStorage | None = None) -> None:
        self.db = db
        self.storage = storage or LocalImageStorage()
        self.normalizer = IngredientNormalizer(db)

    def _image_and_user(self, image_id: UUID, requested_user: Optional[UUID]) -> tuple[UploadedImage, Optional[UUID], bytes]:
        image = self.db.get(UploadedImage, image_id)
        if image is None:
            raise HTTPException(status_code=404, detail="Uploaded image not found")
        effective_user = requested_user or image.user_id
        if requested_user is not None:
            if self.db.get(User, requested_user) is None:
                raise HTTPException(status_code=404, detail="User not found")
            if image.user_id is not None and image.user_id != requested_user:
                raise HTTPException(status_code=403, detail="Image does not belong to this user")
        try:
            image_bytes = self.storage.read(image.storage_key)
        except (OSError, ValueError):
            raise HTTPException(status_code=410, detail="Uploaded image is no longer available")
        return image, effective_user, image_bytes

    def _normalize_yolo(self, result: YoloResult) -> list[IngredientPrediction]:
        predictions: list[IngredientPrediction] = []
        for detection in result.detections:
            normalized = self.normalizer.normalize(detection.class_name)
            predictions.append(IngredientPrediction(
                original_name=detection.class_name,
                canonical_name=normalized.canonical_name,
                ingredient_id=normalized.ingredient_id,
                confidence=detection.confidence,
                requires_confirmation=True,
                unresolved=normalized.unresolved,
                source="yolo",
                bounding_box=detection.bbox.model_dump(),  # detector and API use separate BoundingBox classes
            ))
        return predictions

    def _normalize_vlm(self, analysis: VisionAnalysis) -> list[IngredientPrediction]:
        predictions: list[IngredientPrediction] = []
        for item in analysis.ingredients:
            normalized = self.normalizer.normalize(item.name)
            predictions.append(IngredientPrediction(
                original_name=item.name,
                canonical_name=normalized.canonical_name,
                ingredient_id=normalized.ingredient_id,
                visual_description=item.visual_description,
                confidence=item.confidence,
                requires_confirmation=True,
                unresolved=normalized.unresolved,
                source="vlm",
            ))
        return predictions

    def _save_detection(
        self,
        image: UploadedImage,
        user_id: Optional[UUID],
        method: str,
        yolo_result: YoloResult | None,
        vlm_result: VisionAnalysis | None,
        provider_name: str | None,
        provider_model: str | None,
        warnings: list[str],
    ) -> DetectionResponse:
        predictions = self._normalize_yolo(yolo_result) if yolo_result is not None else []
        if vlm_result is not None:
            predictions.extend(self._normalize_vlm(vlm_result))
        predictions = merge_predictions(predictions)  # the raw per-box results are still stored in raw_detection_results
        raw: dict[str, object] = {}
        model_names: list[str] = []
        if yolo_result is not None:
            raw["yolo"] = yolo_result.model_dump(mode="json")
            if yolo_result.model_name:
                model_names.append(f"yolo:{yolo_result.model_name}")
        if vlm_result is not None:
            raw["vlm"] = vlm_result.model_dump(mode="json")
            if provider_model:
                model_names.append(f"{provider_name}:{provider_model}")
        normalized_results: dict[str, object] = {
            "ingredients": [item.model_dump(mode="json") for item in predictions],
            "unknown_objects": vlm_result.unknown_objects if vlm_result else [],
            "warnings": warnings + (vlm_result.warnings if vlm_result else []),
        }
        metadata: dict[str, object] = {
            "models": model_names,
            "provider": provider_name,
            "confidence_semantics": "model-reported, not calibrated probabilities",
            "detection_timestamp": datetime.now(timezone.utc).isoformat(),
        }
        record = IngredientDetection(
            user_id=user_id,
            image_id=image.id,
            image_path=image.storage_key,
            model_name=", ".join(model_names) or None,
            detection_method=method,
            raw_detection_results=raw,
            normalized_results=normalized_results,
            confidence_metadata=metadata,
            confirmed_results=[],
            requires_confirmation=True,
        )
        self.db.add(record)
        try:
            self.db.commit()
        except SQLAlchemyError as exc:
            self.db.rollback()
            raise HTTPException(status_code=503, detail="Detection results could not be saved") from exc
        return DetectionResponse(
            detection_id=record.id,
            image_id=image.id,
            status="requires_confirmation" if predictions else "recognition_unavailable",
            detection_method=method,
            provider=provider_name,
            model_name=record.model_name,
            yolo_available=bool(yolo_result and yolo_result.available),
            vlm_used=vlm_result is not None,
            ingredients=predictions,
            unknown_objects=vlm_result.unknown_objects if vlm_result else [],
            warnings=normalized_results["warnings"],
        )

    async def detect_vlm(self, image_id: UUID, user_id: Optional[UUID]) -> DetectionResponse:
        image, effective_user, image_bytes = self._image_and_user(image_id, user_id)
        try:
            provider = get_vision_provider()
        except VisionProviderUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        try:
            result = await provider.analyze(image_bytes, "image/jpeg")
        except VisionProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return self._save_detection(image, effective_user, "vlm", None, result, provider.provider_name, provider.model_name, [])

    async def detect_yolo(self, image_id: UUID, user_id: Optional[UUID]) -> DetectionResponse:
        image, effective_user, image_bytes = self._image_and_user(image_id, user_id)
        result = get_yolo_detector().predict(image_bytes)
        if not result.available:
            raise HTTPException(status_code=503, detail=result.warning or "Ingredient-specific YOLO weights are unavailable")
        return self._save_detection(image, effective_user, "yolo", result, None, None, None, [result.warning] if result.warning else [])

    async def detect_hybrid(self, image_id: UUID, user_id: Optional[UUID]) -> DetectionResponse:
        image, effective_user, image_bytes = self._image_and_user(image_id, user_id)
        yolo_result = get_yolo_detector().predict(image_bytes)
        try:
            result = await run_hybrid(image_bytes, "image/jpeg", yolo_result)
        except VisionProviderError as exc:
            # Preserve a usable YOLO-only result if the optional VLM provider fails.
            return self._save_detection(image, effective_user, "hybrid", yolo_result, None, None, None, [str(exc)])
        return self._save_detection(
            image, effective_user, "hybrid", result.yolo, result.vlm,
            result.provider_name, result.provider_model, result.warnings,
        )


def get_detection_record(db: Session, detection_id: UUID) -> DetectionRecordResponse:
    record = db.scalar(select(IngredientDetection).where(IngredientDetection.id == detection_id))
    if record is None:
        raise HTTPException(status_code=404, detail="Detection not found")
    return DetectionRecordResponse(
        detection_id=record.id,
        image_id=record.image_id,
        status="requires_confirmation" if record.requires_confirmation else "confirmed",
        detection_method=record.detection_method,
        model_name=record.model_name,
        raw_predictions=record.raw_detection_results,
        normalized_predictions=record.normalized_results,
        confirmed_ingredients=record.confirmed_results,
        confidence_metadata=record.confidence_metadata,
        created_at=record.created_at,
    )
