from __future__ import annotations

import io
import sys
from types import ModuleType, SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.detection.detection_schema import BoundingBox, YoloDetection, YoloResult
from app.ai.detection.hybrid_detector import run_hybrid
from app.ai.detection.yolo_detector import YoloDetector
from app.ai.vision.base import VisionProviderError
from app.models import Ingredient, IngredientDetection, UploadedImage, User, UserIngredient
from app.schemas.image_schema import VisionAnalysis, VisionIngredient
from app.services.detection_service import DetectionService
from app.services.image_service import sanitize_filename
from app.services.image_storage import LocalImageStorage
from app.utils.image_utils import ImageTooLargeError, InvalidImageError, process_image
from app.models import IngredientDetection


def make_image(format_name: str = "JPEG", size: tuple[int, int] = (320, 180), exif_orientation: int | None = None) -> bytes:
    image = Image.new("RGB", size, color=(170, 60, 40))
    if exif_orientation is not None:
        exif = Image.Exif()
        exif[274] = exif_orientation
        image.info["exif"] = exif.tobytes()
    output = io.BytesIO()
    image.save(output, format=format_name, exif=image.info.get("exif", b""))
    return output.getvalue()


def test_filename_sanitization_handles_untrusted_windows_paths() -> None:
    assert sanitize_filename(r"C:\\Users\\person\\photo.png") == "photo.png"


@pytest.mark.parametrize("format_name", ["JPEG", "PNG", "WEBP"])
def test_image_formats_are_validated_and_reencoded(format_name: str) -> None:
    result = process_image(make_image(format_name, (1900, 900)))
    assert result.source_format == format_name
    assert result.processed_width == 1536
    assert result.processed_height == 728
    with Image.open(io.BytesIO(result.data)) as output:
        assert output.format == "JPEG"
        assert output.mode == "RGB"


def test_invalid_unsupported_and_corrupt_images_rejected() -> None:
    with pytest.raises(InvalidImageError):
        process_image(b"this is not an image")
    bmp = io.BytesIO()
    Image.new("RGB", (10, 10)).save(bmp, format="BMP")
    with pytest.raises(InvalidImageError, match="Only JPEG"):
        process_image(bmp.getvalue())
    with pytest.raises(InvalidImageError):
        process_image(b"\xff\xd8\xff\x00\x00broken")


def test_exif_orientation_is_applied_before_resize() -> None:
    result = process_image(make_image("JPEG", (120, 60), exif_orientation=6))
    assert (result.processed_width, result.processed_height) == (60, 120)


def test_excessive_pixel_dimensions_rejected() -> None:
    large = io.BytesIO()
    Image.new("1", (5001, 8000)).save(large, format="PNG", optimize=True)
    with pytest.raises(ImageTooLargeError):
        process_image(large.getvalue())


def test_upload_endpoint_stores_only_private_processed_image(client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    import app.api.image_upload as upload_module

    monkeypatch.setattr(upload_module, "LocalImageStorage", lambda: LocalImageStorage(tmp_path))
    response = client.post(
        "/api/images/upload",
        files={"file": ("../../private/photo.png", make_image("PNG", (60, 40)), "image/png")},
    )
    assert response.status_code == 201
    payload = response.json()
    assert payload["filename"].endswith(".jpg")
    assert payload["original_width"] == 60
    assert payload["processed_width"] == 60
    assert payload["format"] == "JPEG"
    assert "/" not in payload["filename"] and ".." not in payload["filename"]
    asset = db_session.get(UploadedImage, payload["image_id"])
    assert asset is not None and asset.storage_key == payload["filename"]
    assert asset.original_filename == "photo.png"
    saved = tmp_path / payload["filename"]
    assert saved.exists() and saved.stat().st_mode & 0o777 == 0o600
    with Image.open(saved) as processed:
        assert processed.format == "JPEG"


def test_upload_endpoint_rejects_bad_and_oversized_content(client: TestClient) -> None:
    bad = client.post("/api/images/upload", files={"file": ("photo.jpg", b"not really jpeg", "image/jpeg")})
    assert bad.status_code == 415
    too_big = client.post("/api/images/upload", files={"file": ("large.png", b"x" * (10 * 1024 * 1024 + 1), "image/png")})
    assert too_big.status_code == 413


def test_yolo_missing_weights_report_unavailable(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    from app.core import config

    monkeypatch.setattr(config.settings, "YOLO_MODEL_PATH", str(tmp_path / "missing.pt"))
    monkeypatch.setattr(config.settings, "YOLO_DATA_CONFIG", str(tmp_path / "data.yaml"))
    detector = YoloDetector()
    result = detector.predict(make_image())
    assert not result.available
    assert "weights are unavailable" in (result.warning or "")


def test_yolo_loads_custom_mapping_and_returns_boxes(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    from app.core import config

    weights = tmp_path / "ingredient.pt"
    weights.write_bytes(b"mocked weights")
    data_yaml = tmp_path / "data.yaml"
    data_yaml.write_text("names:\n  0: tomato\n")

    class Tensor:
        def __init__(self, value): self.value = value
        def cpu(self): return self
        def int(self): return self
        def tolist(self): return self.value

    boxes = SimpleNamespace(xyxy=Tensor([[1, 2, 10, 12]]), conf=Tensor([0.91]), cls=Tensor([0]))

    class FakeModel:
        names = {0: "tomato"}
        def predict(self, **kwargs): return [SimpleNamespace(boxes=boxes, names=self.names)]

    fake_ultralytics = ModuleType("ultralytics")
    fake_ultralytics.YOLO = lambda _path: FakeModel()
    monkeypatch.setitem(sys.modules, "ultralytics", fake_ultralytics)
    monkeypatch.setattr(config.settings, "YOLO_MODEL_PATH", str(weights))
    monkeypatch.setattr(config.settings, "YOLO_DATA_CONFIG", str(data_yaml))
    detector = YoloDetector()
    result = detector.predict(make_image())
    assert result.available
    assert len(result.detections) == 1
    assert result.detections[0].class_name == "tomato"
    assert result.detections[0].bbox.x2 == 10
    assert result.detections[0].confidence == pytest.approx(0.91)


def test_generic_yolo_class_names_are_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    from app.core import config

    weights = tmp_path / "generic.pt"
    weights.write_bytes(b"mocked weights")
    data_yaml = tmp_path / "data.yaml"
    data_yaml.write_text("names:\n  0: tomato\n")
    fake_ultralytics = ModuleType("ultralytics")
    fake_ultralytics.YOLO = lambda _path: SimpleNamespace(names={0: "person"})
    monkeypatch.setitem(sys.modules, "ultralytics", fake_ultralytics)
    monkeypatch.setattr(config.settings, "YOLO_MODEL_PATH", str(weights))
    monkeypatch.setattr(config.settings, "YOLO_DATA_CONFIG", str(data_yaml))
    result = YoloDetector().predict(make_image())
    assert not result.available
    assert "do not match" in (result.warning or "")


class FakeVisionProvider:
    provider_name = "test"
    model_name = "mock-vision"
    def __init__(self): self.calls = 0
    async def analyze(self, image_bytes: bytes, mime_type: str) -> VisionAnalysis:
        self.calls += 1
        return VisionAnalysis(ingredients=[VisionIngredient(name="tomato", confidence=0.72)])


@pytest.mark.asyncio
async def test_hybrid_skips_vlm_for_confident_yolo_when_always_run_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.ai.detection.hybrid_detector as module
    provider = FakeVisionProvider()
    monkeypatch.setattr(module, "get_vision_provider", lambda: provider)
    monkeypatch.setattr(module.settings, "HYBRID_ALWAYS_RUN_VLM", False)
    yolo = YoloResult(available=True, detections=[YoloDetection(class_name="tomato", confidence=0.91, bbox=BoundingBox(x1=0, y1=0, x2=20, y2=20))])
    result = await run_hybrid(b"image", "image/jpeg", yolo)
    assert result.vlm is None and provider.calls == 0


@pytest.mark.asyncio
async def test_hybrid_runs_vlm_even_for_confident_yolo_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    # YOLO only knows ~30 classes; a fridge photo needs the vision LLM to name everything else.
    import app.ai.detection.hybrid_detector as module
    provider = FakeVisionProvider()
    monkeypatch.setattr(module, "get_vision_provider", lambda: provider)
    yolo = YoloResult(available=True, detections=[YoloDetection(class_name="tomato", confidence=0.91, bbox=BoundingBox(x1=0, y1=0, x2=20, y2=20))])
    result = await run_hybrid(b"image", "image/jpeg", yolo)
    assert result.vlm is not None and provider.calls == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("yolo", [
    YoloResult(available=True, detections=[YoloDetection(class_name="tomato", confidence=0.1, bbox=BoundingBox(x1=0, y1=0, x2=20, y2=20))]),
    YoloResult(available=False, warning="weights missing"),
])
async def test_hybrid_uses_vlm_for_uncertain_or_unavailable_yolo(monkeypatch: pytest.MonkeyPatch, yolo: YoloResult) -> None:
    import app.ai.detection.hybrid_detector as module
    provider = FakeVisionProvider()
    monkeypatch.setattr(module, "get_vision_provider", lambda: provider)
    result = await run_hybrid(b"image", "image/jpeg", yolo)
    assert result.vlm is not None
    assert provider.calls == 1


def test_predictions_remain_separate_until_user_confirms_subset(client: TestClient, db_session: Session) -> None:
    user = User(name="Test Cook", email=f"{uuid4()}@example.test", password_hash="not-a-real-password")
    tomato = Ingredient(canonical_name="tomato", category="vegetable")
    capsicum = Ingredient(canonical_name="capsicum", category="vegetable")
    db_session.add_all([user, tomato, capsicum]); db_session.flush()
    record = IngredientDetection(
        user_id=user.id, image_path="private/mock.jpg", detection_method="hybrid",
        raw_detection_results={"vlm": {"ingredients": ["tomato", "capsicum"]}},
        normalized_results={"ingredients": [{"ingredient_id": tomato.id}, {"ingredient_id": capsicum.id}]},
        confidence_metadata={"confidence_semantics": "model-reported"}, confirmed_results=[], requires_confirmation=True,
    )
    db_session.add(record); db_session.commit()
    detection_id = str(record.id)

    # A prediction record is not inventory.
    assert db_session.scalars(select(UserIngredient).where(UserIngredient.user_id == user.id)).all() == []
    response = client.post("/api/ingredients/confirm", json={"detection_id": detection_id, "user_id": str(user.id), "ingredient_ids": [tomato.id, tomato.id]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["canonical_name"] for item in body["confirmed_ingredients"]] == ["tomato"]
    assert body["inventory_updated"] is True
    inventory = db_session.scalars(select(UserIngredient).where(UserIngredient.user_id == user.id)).all()
    assert len(inventory) == 1 and inventory[0].ingredient_id == tomato.id

    # Repeating confirmation stays idempotent; raw model output remains intact.
    again = client.post("/api/ingredients/confirm", json={"detection_id": detection_id, "ingredient_ids": [tomato.id]})
    assert again.status_code == 200
    assert len(db_session.scalars(select(UserIngredient).where(UserIngredient.user_id == user.id)).all()) == 1
    persisted = db_session.get(IngredientDetection, record.id)
    assert persisted.raw_detection_results["vlm"]["ingredients"] == ["tomato", "capsicum"]
    assert persisted.confirmed_results[0]["canonical_name"] == "tomato"


def test_anonymous_confirmation_does_not_create_inventory(client: TestClient, db_session: Session) -> None:
    tomato = Ingredient(canonical_name="tomato", category="vegetable")
    db_session.add(tomato); db_session.flush()
    record = IngredientDetection(
        image_path="private/anonymous.jpg", detection_method="vlm",
        raw_detection_results={"ingredients": ["tomato"]}, normalized_results={},
        confidence_metadata={}, confirmed_results=[], requires_confirmation=True,
    )
    db_session.add(record); db_session.commit()
    response = client.post("/api/ingredients/confirm", json={"detection_id": str(record.id), "ingredient_ids": [tomato.id]})
    assert response.status_code == 200
    assert response.json()["inventory_updated"] is False
    assert db_session.scalars(select(UserIngredient)).all() == []


def test_confirmation_rejects_unknown_ingredient_without_changing_prediction(client: TestClient, db_session: Session) -> None:
    record = IngredientDetection(
        image_path="private/mock.jpg", detection_method="vlm", raw_detection_results={"x": 1},
        normalized_results={}, confidence_metadata={}, confirmed_results=[], requires_confirmation=True,
    )
    db_session.add(record); db_session.commit()
    response = client.post("/api/ingredients/confirm", json={"detection_id": str(record.id), "ingredient_ids": [999999]})
    assert response.status_code == 422
    db_session.refresh(record)
    assert record.requires_confirmation is True and record.confirmed_results == []
