from __future__ import annotations

from dataclasses import dataclass

from app.ai.detection.detection_schema import YoloResult
from app.ai.vision.base import VisionProvider, VisionProviderUnavailable
from app.ai.vision.vision_factory import get_vision_provider
from app.core.config import settings
from app.schemas.image_schema import VisionAnalysis


@dataclass(frozen=True)
class HybridResult:
    yolo: YoloResult
    vlm: VisionAnalysis | None
    provider_name: str | None
    provider_model: str | None
    warnings: list[str]


async def run_hybrid(image_bytes: bytes, mime_type: str, yolo_result: YoloResult) -> HybridResult:
    warnings: list[str] = []
    uncertain = settings.HYBRID_ALWAYS_RUN_VLM or not yolo_result.available or not yolo_result.detections or any(
        detection.confidence < settings.YOLO_CONFIDENCE_THRESHOLD for detection in yolo_result.detections
    )
    if not yolo_result.available and yolo_result.warning:
        warnings.append(yolo_result.warning)
    if not uncertain:
        return HybridResult(yolo_result, None, None, None, warnings)
    try:
        provider: VisionProvider = get_vision_provider()
    except VisionProviderUnavailable as exc:
        warnings.append(str(exc))
        return HybridResult(yolo_result, None, None, None, warnings)
    analysis = await provider.analyze(image_bytes, mime_type)
    return HybridResult(yolo_result, analysis, provider.provider_name, provider.model_name, warnings)
