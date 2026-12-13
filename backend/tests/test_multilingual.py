"""Multilingual support: language resolution, localised catalog content, translated generated recipes."""
from __future__ import annotations

import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.providers.base import ProviderError
from app.api.chat import build_system_prompt
from app.core.i18n import normalize_language
from app.database import translations as translations_module
from app.models import GeneratedRecipe, Ingredient, IngredientAlias, Recipe, RecipeIngredient, RecipeStep, Substitution
from app.services import generated_translation
from app.services.ingredient_normalizer import IngredientNormalizer


@pytest.mark.parametrize(("value", "expected"), [
    (None, "en"), ("", "en"), ("hi", "hi"), ("fr-FR,fr;q=0.9,en;q=0.8", "fr"), ("de,kn;q=0.8", "kn"), ("de", "en"), ("TA", "ta"),
])
def test_language_resolution(value, expected):
    assert normalize_language(value) == expected


@pytest.mark.parametrize(("typed", "expected"), [
    ("टमाटर", "tomato"), ("ಟೊಮೆಟೊ", "tomato"), ("தக்காளி", "tomato"), ("Tomate", "tomato"),
    ("œufs", "egg"), ("oeufs", "egg"), ("  टमाटर! ", "tomato"),
])
def test_indic_and_french_names_resolve_to_the_same_ingredient(db_session: Session, tmp_path, monkeypatch, typed, expected):
    data = {"tomato": {"hi": "टमाटर", "kn": "ಟೊಮೆಟೊ", "ta": "தக்காளி", "fr": "tomate"}, "egg": {"fr": "œuf"}}
    (tmp_path / "ingredients.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(translations_module, "DATA_DIR", tmp_path)
    db_session.add_all([Ingredient(canonical_name="tomato", category="vegetable"), Ingredient(canonical_name="egg", category="protein")])
    db_session.commit()
    translations_module.apply_translations(db_session)
    translations_module.apply_translations(db_session)  # idempotent
    assert IngredientNormalizer(db_session).normalize(typed).canonical_name == expected
    assert db_session.query(IngredientAlias).filter_by(alias="टमाटर").count() == 1


def test_catalog_content_is_localised_on_request(client: TestClient, db_session: Session) -> None:
    tomato = Ingredient(canonical_name="tomato", category="vegetable", translations={"hi": "टमाटर"})
    rice = Ingredient(canonical_name="rice", category="grain", translations={"hi": "चावल"})
    lemon = Ingredient(canonical_name="lemon", category="fruit")
    lime = Ingredient(canonical_name="lime", category="fruit", translations={"hi": "नींबू"})
    db_session.add_all([tomato, rice, lemon, lime])
    db_session.flush()
    recipe = Recipe(name="Tomato Rice", description="Rice cooked with tomato.", cuisine="Indian",
                    translations={"hi": {"name": "टमाटर चावल", "description": "टमाटर के साथ पका चावल।", "steps": ["टमाटर पकाएँ।"]}})
    db_session.add(recipe)
    db_session.flush()
    db_session.add_all([RecipeIngredient(recipe_id=recipe.id, ingredient_id=tomato.id, quantity=2, unit="pieces", is_optional=False),
                        RecipeIngredient(recipe_id=recipe.id, ingredient_id=rice.id, quantity=1, unit="cup", is_optional=False),
                        RecipeStep(recipe_id=recipe.id, step_number=1, instruction="Cook the tomato.")])
    db_session.add(Substitution(ingredient_id=lemon.id, substitute_id=lime.id, substitution_ratio=1, compatibility_notes="Use lime.",
                                notes_translations={"hi": "नींबू इस्तेमाल करें।"}, dietary_tags={}))
    db_session.commit()

    english = client.get(f"/api/recipes/{recipe.id}").json()
    assert english["name"] == "Tomato Rice" and english["steps"][0]["instruction"] == "Cook the tomato."

    hindi = client.get(f"/api/recipes/{recipe.id}", headers={"Accept-Language": "hi"}).json()
    assert hindi["name"] == "टमाटर चावल" and hindi["steps"][0]["instruction"] == "टमाटर पकाएँ।"
    assert [i["ingredient_name"] for i in hindi["ingredients"]] == ["टमाटर", "चावल"]

    # a language with no stored translation falls back to English, never to a blank
    assert client.get(f"/api/recipes/{recipe.id}?lang=kn").json()["name"] == "Tomato Rice"
    assert client.get("/api/recipes", params={"lang": "hi"}).json()["items"][0]["name"] == "टमाटर चावल"

    rec = client.post("/api/recipes/recommend", json={"ingredients": ["tomato"], "limit": 5}, headers={"Accept-Language": "hi"}).json()
    assert rec["recommendations"][0]["recipe_name"] == "टमाटर चावल"
    assert rec["recommendations"][0]["matched_ingredients"] == ["tomato"]  # logic stays on canonical English names

    sub = client.get("/api/ingredients/substitutions", params={"names": "lemon", "lang": "hi"}).json()["substitutions"]["lemon"][0]
    assert sub["name"] == "नींबू" and sub["notes"] == "नींबू इस्तेमाल करें।"
    assert client.get("/api/ingredients").json()[0]["translations"] is not None


def test_chat_prompt_asks_for_the_selected_language():
    assert "Always reply in" not in build_system_prompt({})
    prompt = build_system_prompt({}, "kn")
    assert "Kannada" in prompt and "ಕನ್ನಡ" in prompt


# --- generated recipes -------------------------------------------------------------------------------------------

def _recipe_data() -> dict:
    return {
        "generation_id": "00000000-0000-0000-0000-000000000001", "recipe_name": "Tomato curry", "description": "A simple curry.",
        "cuisine": "Indian", "meal_type": "main", "difficulty": "easy", "servings": 2, "preparation_time": 5, "cooking_time": 10,
        "total_time": 15, "ingredients": [{"name": "tomatoes", "normalized_name": "tomato", "quantity": 2, "unit": "pieces", "status": "available", "optional": False},
                                          {"name": "curry leaves", "normalized_name": None, "quantity": 5, "unit": "pieces", "status": "unknown", "optional": False}],
        "instructions": [{"step": 1, "title": "Cook", "description": "Cook the tomatoes.", "duration_minutes": 10}],
        "dietary_tags": {}, "substitutions": ["Use lime for tamarind."], "cooking_tips": ["Stir often."],
        "retrieved_recipe_ids": [], "generation_metadata": {},
    }


@pytest.fixture
def fake_translator(monkeypatch):
    calls: list[tuple[list[str], str]] = []

    async def fake(texts, language):
        calls.append((texts, language))
        return [f"[{language}] {t}" for t in texts]

    monkeypatch.setattr(generated_translation, "translate_texts", fake)
    return calls


def test_generated_recipe_is_translated_once_cached_and_keeps_english_source(db_session: Session, fake_translator) -> None:
    db_session.add(Ingredient(canonical_name="tomato", category="vegetable", translations={"ta": "தக்காளி"}))
    record = GeneratedRecipe(request_data={}, recipe_data=_recipe_data(), provider="p", model="m", retrieved_recipe_ids=[], validation_status="validated")
    db_session.add(record)
    db_session.commit()

    shown = asyncio.run(generated_translation.localized_recipe_data(db_session, record, "ta"))
    assert shown["language"] == "ta" and shown["recipe_name"] == "[ta] Tomato curry"
    assert shown["ingredients"][0]["display_name"] == "தக்காளி"                      # catalog translation, no LLM needed
    assert shown["ingredients"][1]["display_name"] == "[ta] curry leaves"            # unknown name goes through the LLM
    assert shown["instructions"][0]["description"] == "[ta] Cook the tomatoes."
    assert shown["ingredients"][0]["name"] == "tomatoes"                              # English source untouched
    assert record.recipe_data["recipe_name"] == "Tomato curry"

    asyncio.run(generated_translation.localized_recipe_data(db_session, record, "ta"))
    assert len(fake_translator) == 1                                                   # second view served from cache
    assert asyncio.run(generated_translation.localized_recipe_data(db_session, record, "en"))["recipe_name"] == "Tomato curry"
    assert len(fake_translator) == 1


def test_generated_detail_endpoint_falls_back_to_english_if_translation_fails(client: TestClient, db_session: Session, monkeypatch) -> None:
    record = GeneratedRecipe(request_data={}, recipe_data=_recipe_data(), provider="p", model="m", retrieved_recipe_ids=[], validation_status="validated")
    db_session.add(record)
    db_session.commit()

    async def boom(texts, language):
        raise ProviderError("down", "translation_failed", 502)

    monkeypatch.setattr(generated_translation, "translate_texts", boom)
    response = client.get(f"/api/recipes/generated/{record.id}", headers={"Accept-Language": "fr"})
    assert response.status_code == 200 and response.json()["recipe_name"] == "Tomato curry" and response.json()["language"] == "en"


def test_refine_checks_restrictions_on_the_english_meaning_of_a_translated_instruction(db_session: Session, monkeypatch) -> None:
    from app.schemas.generation import GenerationRequest
    from app.services import recipe_generation_service as service_module

    seen: dict[str, object] = {}

    async def fake_translate(texts, language):
        seen["translated"] = (texts, language)
        return ["without onion, make it vegan"]

    async def fake_generate(self, request, previous=None, language="en"):
        seen["request"] = request
        seen["language"] = language
        return "ok"

    monkeypatch.setattr(service_module, "translate_texts", fake_translate)
    monkeypatch.setattr(service_module.RecipeGenerationService, "generate", fake_generate)
    record = GeneratedRecipe(request_data=GenerationRequest(ingredients=["tomato"]).model_dump(mode="json"),
                             recipe_data={**_recipe_data(), "ingredients": [{"name": "tomato", "quantity": 1, "unit": "piece"}]}, provider="p", model="m",
                             retrieved_recipe_ids=[], validation_status="validated")
    db_session.add(record)
    db_session.commit()

    result = asyncio.run(service_module.RecipeGenerationService(db_session).refine(record.id, "प्याज़ के बिना, वीगन बनाएँ", language="hi"))
    assert result == "ok" and seen["translated"][1] == "en"
    request = seen["request"]
    assert "onion" in [name.casefold() for name in request.excluded_ingredients] and "vegan" in request.dietary_preferences
    assert seen["language"] == "hi"
