from __future__ import annotations

import hashlib
import threading
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import yaml

from app.ai.detection.detection_schema import BoundingBox, YoloDetection, YoloResult
from app.core.config import settings

PROJECT_ROOT = Path(__file__).resolve().parents[4]


def resolve_project_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()


class YoloDetector:
    """Lazy-loaded detector. It refuses models unless class names match our ingredient dataset."""

    def __init__(self) -> None:
        self.model_path = resolve_project_path(settings.YOLO_MODEL_PATH)
        self.data_path = resolve_project_path(settings.YOLO_DATA_CONFIG)
        self.confidence = settings.YOLO_CONFIDENCE_THRESHOLD
        self.iou = settings.YOLO_IOU_THRESHOLD
        self._model: Any | None = None
        self._expected_classes: set[str] = set()
        self._model_version: str | None = None
        self._lock = threading.Lock()
        self._load_error: str | None = None

    def _load(self) -> bool:
        if self._model is not None:
            return True
        if self._load_error:
            return False
        if not self.model_path.is_file():
            self._load_error = "Ingredient-specific YOLO weights are unavailable"
            return False
        if not self.data_path.is_file():
            self._load_error = "The ingredient class mapping file is unavailable"
            return False
        try:
            data_config = yaml.safe_load(self.data_path.read_text()) or {}
            raw_names = data_config.get("names")
            if isinstance(raw_names, dict):
                expected = {str(name).strip().lower() for name in raw_names.values()}
            elif isinstance(raw_names, list):
                expected = {str(name).strip().lower() for name in raw_names}
            else:
                self._load_error = "The YOLO dataset config has no ingredient class names"
                return False
            if not expected or any(not name for name in expected):
                self._load_error = "The YOLO dataset config has invalid ingredient class names"
                return False
            from ultralytics import YOLO

            model = YOLO(str(self.model_path))
            raw_model_names = model.names
            model_names = {str(name).strip().lower() for name in raw_model_names.values()} if isinstance(raw_model_names, dict) else {str(name).strip().lower() for name in raw_model_names}
            if model_names != expected:
                self._load_error = "YOLO weights do not match the configured ingredient class mapping"
                return False
            self._expected_classes = expected
            self._model = model
            self._model_version = self._weight_digest(self.model_path)
            return True
        except Exception as exc:
            self._load_error = f"YOLO could not load configured ingredient weights ({type(exc).__name__})"
            return False

    @staticmethod
    def _weight_digest(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()[:16]

    @property
    def available(self) -> bool:
        if self._model is not None:
            return True
        if not self.model_path.is_file() or not self.data_path.is_file():
            return False
        with self._lock:
            return self._load()

    @property
    def unavailable_reason(self) -> str | None:
        if not self.available:
            return self._load_error or "Ingredient-specific YOLO is unavailable"
        return None

    def predict(self, image_bytes: bytes) -> YoloResult:
        with self._lock:
            if not self._load():
                return YoloResult(available=False, warning=self._load_error)
            model = self._model
        encoded = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        if frame is None:
            return YoloResult(available=False, warning="Processed image could not be decoded")
        try:
            results = model.predict(
                source=frame,
                conf=self.confidence,
                iou=self.iou,
                verbose=False,
                save=False,
            )
            detections: list[YoloDetection] = []
            for result in results:
                boxes = getattr(result, "boxes", None)
                if boxes is None:
                    continue
                names = result.names
                coordinates = boxes.xyxy.cpu().tolist()
                confidences = boxes.conf.cpu().tolist()
                class_ids = boxes.cls.int().cpu().tolist()
                for coords, confidence, class_id in zip(coordinates, confidences, class_ids):
                    class_name = str(names[class_id]).strip().lower()
                    if class_name not in self._expected_classes:
                        continue
                    detections.append(YoloDetection(
                        class_name=class_name,
                        confidence=float(confidence),
                        bbox=BoundingBox(x1=coords[0], y1=coords[1], x2=coords[2], y2=coords[3]),
                    ))
            return YoloResult(
                available=True,
                model_name=self.model_path.name,
                model_version=self._model_version,
                detections=detections,
            )
        except Exception as exc:
            return YoloResult(available=True, model_name=self.model_path.name, model_version=self._model_version, warning=f"YOLO inference failed ({type(exc).__name__})")


_default_detector = YoloDetector()


def get_yolo_detector() -> YoloDetector:
    return _default_detector
