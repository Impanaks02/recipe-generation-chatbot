from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.ai.providers.base import GenerationOutputError
from app.database.dependencies import get_db
from app.main import app
from app.schemas.generation import GeneratedRecipeResponse
from app.services.recipe_generation_service import RecipeGenerationService


def _response() -> GeneratedRecipeResponse:
    return GeneratedRecipeResponse(
        generation_id=uuid4(), recipe_name="Tomato rice", description="Simple rice with tomato.",
        cuisine="Chinese", meal_type="main", difficulty="easy", servings=2,
        preparation_time=10, cooking_time=15, total_time=25,
        ingredients=[{"name": "tomato", "normalized_name": "tomato", "ingredient_id": 1,
                      "quantity": 1, "unit": "piece", "status": "available", "optional": False}],
        instructions=[{"step": 1, "title": "Cook", "description": "Cook the tomato and rice.", "duration_minutes": 15}],
        dietary_tags={}, substitutions=[], cooking_tips=[], retrieved_recipe_ids=[],
        generation_metadata={"provider": "gemini", "model": "gemini-3.8-flash", "used_rag": False},
    )


def _install_fake_db():
    def override_get_db():
        yield object()
    app.dependency_overrides[get_db] = override_get_db


def test_generate_endpoint_returns_successful_structured_response(monkeypatch):
    async def fake_generate(self, payload, **_kwargs):
        return _response()
    monkeypatch.setattr(RecipeGenerationService, "generate", fake_generate)
    _install_fake_db()
    try:
        with TestClient(app) as client:
            response = client.post("/api/recipes/generate", json={"ingredients": ["tomato"], "servings": 2})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["recipe_name"] == "Tomato rice"
    assert response.json()["generation_metadata"]["provider"] == "gemini"


def test_generate_endpoint_returns_safe_diagnostic_for_invalid_provider_output(monkeypatch):
    async def fail_generation(self, payload, **_kwargs):
        raise GenerationOutputError(
            "The AI provider response did not meet the required recipe schema after a correction attempt.",
            "recipe_schema_validation",
        )
    monkeypatch.setattr(RecipeGenerationService, "generate", fail_generation)
    _install_fake_db()
    try:
        with TestClient(app) as client:
            response = client.post("/api/recipes/generate", json={"ingredients": ["tomato"], "servings": 2})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 502
    assert response.json()["detail"] == "The AI provider response did not meet the required recipe schema after a correction attempt."
    assert "ValidationError" not in response.text
