from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai.vision.base import VisionProviderError, VisionProviderUnavailable
from app.ai.vision.gemini_vision import GeminiVisionProvider
from app.ai.vision.openai_vision import OpenAIVisionProvider
from app.ai.vision.vision_factory import get_vision_provider
from app.models import Ingredient, IngredientAlias
from app.schemas.image_schema import VisionAnalysis
from app.services.ingredient_normalizer import IngredientNormalizer


def test_vision_schema_supports_multiple_and_unknown_objects() -> None:
    analysis = VisionAnalysis.model_validate_json(json.dumps({
        "ingredients": [
            {"name": "tomato", "visual_description": "red round produce", "confidence": 0.91, "requires_confirmation": False},
            {"name": "capsicum", "visual_description": "green bell-shaped produce", "confidence": 0.62, "requires_confirmation": True},
        ],
        "unknown_objects": ["unidentified leafy item"],
        "warnings": ["One item is partly obscured."],
    }))
    assert [item.name for item in analysis.ingredients] == ["tomato", "capsicum"]
    assert analysis.unknown_objects == ["unidentified leafy item"]


def test_vision_schema_rejects_invalid_json_and_confidence() -> None:
    with pytest.raises(ValidationError):
        VisionAnalysis.model_validate_json("not json")
    with pytest.raises(ValidationError):
        VisionAnalysis.model_validate({"ingredients": [{"name": "tomato", "confidence": 2.0}]})


@pytest.mark.asyncio
async def test_openai_adapter_parses_mocked_structured_response() -> None:
    provider = OpenAIVisionProvider.__new__(OpenAIVisionProvider)
    provider.model_name = "mock-model"
    expected = VisionAnalysis(ingredients=[{"name": "tomato", "confidence": 0.9}])

    class Responses:
        async def parse(self, **kwargs):
            assert kwargs["model"] == "mock-model"
            assert kwargs["input"][0]["content"][1]["image_url"].startswith("data:image/jpeg;base64,")
            return SimpleNamespace(output_parsed=expected)

    provider.client = SimpleNamespace(responses=Responses())
    result = await provider.analyze(b"jpeg-bytes", "image/jpeg")
    assert result.ingredients[0].name == "tomato"


@pytest.mark.asyncio
async def test_openai_adapter_reports_invalid_or_failed_provider_response() -> None:
    provider = OpenAIVisionProvider.__new__(OpenAIVisionProvider)
    provider.model_name = "mock-model"

    class EmptyResponses:
        async def parse(self, **kwargs): return SimpleNamespace(output_parsed=None)

    provider.client = SimpleNamespace(responses=EmptyResponses())
    with pytest.raises(VisionProviderError, match="no structured output"):
        await provider.analyze(b"jpeg", "image/jpeg")

    class FailedResponses:
        async def parse(self, **kwargs): raise RuntimeError("private provider detail")

    provider.client = SimpleNamespace(responses=FailedResponses())
    with pytest.raises(VisionProviderError) as error:
        await provider.analyze(b"jpeg", "image/jpeg")
    assert "private provider detail" not in str(error.value)


@pytest.mark.asyncio
async def test_provider_timeout_retries_once_then_returns_safe_error() -> None:
    provider = OpenAIVisionProvider.__new__(OpenAIVisionProvider)
    provider.model_name = "mock-model"

    class SlowResponses:
        calls = 0
        async def parse(self, **kwargs):
            self.calls += 1
            raise asyncio.TimeoutError()

    responses = SlowResponses()
    provider.client = SimpleNamespace(responses=responses)
    with pytest.raises(VisionProviderError, match="request failed"):
        await provider.analyze(b"jpeg", "image/jpeg")
    assert responses.calls == 2


def test_missing_provider_key_is_reported_without_api_call(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import config
    monkeypatch.setattr(config.settings, "AI_PROVIDER", "openai")
    monkeypatch.setattr(config.settings, "OPENAI_API_KEY", "")
    get_vision_provider.cache_clear()
    with pytest.raises(VisionProviderUnavailable, match="OPENAI_API_KEY"):
        get_vision_provider()
    get_vision_provider.cache_clear()


@pytest.mark.asyncio
async def test_gemini_adapter_parses_mocked_json_response() -> None:
    provider = GeminiVisionProvider.__new__(GeminiVisionProvider)
    provider.model_name = "mock-gemini"
    expected = VisionAnalysis(ingredients=[{"name": "paneer", "confidence": 0.8}])
    response = SimpleNamespace(text=expected.model_dump_json())

    class Models:
        async def generate_content(self, **kwargs):
            assert kwargs["model"] == "mock-gemini"
            return response

    provider.client = SimpleNamespace(aio=SimpleNamespace(models=Models()))
    result = await provider.analyze(b"jpeg-bytes", "image/jpeg")
    assert result.ingredients[0].name == "paneer"


def test_ingredient_normalizer_exact_canonical_alias_unknown_and_duplicates(db_session: Session) -> None:
    capsicum = Ingredient(canonical_name="capsicum", category="vegetable")
    spring_onion = Ingredient(canonical_name="spring onion", category="vegetable")
    db_session.add_all([capsicum, spring_onion])
    db_session.flush()
    db_session.add_all([
        IngredientAlias(ingredient_id=capsicum.id, alias="bell pepper"),
        IngredientAlias(ingredient_id=spring_onion.id, alias="scallion"),
    ])
    db_session.flush()

    normalizer = IngredientNormalizer(db_session)
    assert normalizer.normalize("  BELL   PEPPER ").canonical_name == "capsicum"
    assert normalizer.normalize("Scallion").canonical_name == "spring onion"
    unknown = normalizer.normalize("dragon fruit")
    assert unknown.unresolved and unknown.canonical_name is None
    duplicates = normalizer.normalize_many(["capsicum", "bell pepper"])
    assert [item.canonical_name for item in duplicates] == ["capsicum", "capsicum"]


def test_yolo_detections_convert_to_api_predictions(db_session: Session) -> None:
    """Regression: the detector's BoundingBox is a different class from the API schema's."""
    from app.ai.detection.detection_schema import BoundingBox, YoloDetection, YoloResult
    from app.services.detection_service import DetectionService

    db_session.add(Ingredient(canonical_name="tomato", category="vegetable"))
    db_session.flush()
    result = YoloResult(available=True, model_name="best.pt", model_version="x", detections=[
        YoloDetection(class_name="tomato", confidence=0.8, bbox=BoundingBox(x1=1, y1=2, x2=30, y2=40)),
    ])
    predictions = DetectionService(db_session)._normalize_yolo(result)
    assert predictions[0].canonical_name == "tomato"
    assert predictions[0].bounding_box.x2 == 30


def test_merge_predictions_collapses_duplicates_and_combines_sources():
    from app.schemas.image_schema import IngredientPrediction as P
    from app.services.detection_service import merge_predictions

    boxes = [P(original_name="tomato", canonical_name="tomato", ingredient_id=1, confidence=c, source="yolo") for c in (0.5, 0.9, 0.6)]
    vlm = [
        P(original_name="Tomatoes", canonical_name="tomato", ingredient_id=1, confidence=0.7, source="vlm"),
        P(original_name="oat milk", canonical_name=None, confidence=0.6, unresolved=True, source="vlm"),
        P(original_name="Oat Milk", canonical_name=None, confidence=0.4, unresolved=True, source="vlm"),
    ]
    merged = merge_predictions(boxes + vlm)
    assert [(m.canonical_name or m.original_name, m.count) for m in merged] == [("tomato", 4), ("oat milk", 2)]
    assert merged[0].confidence == 0.9 and merged[0].source == "yolo+vlm"
