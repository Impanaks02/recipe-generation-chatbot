from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.ai.generation.recipe_validator import RecipeValidationError, validate_and_annotate
from app.ai.providers.base import ProviderResult, classify_provider_exception
from app.ai.providers.base import validation_error_category
from app.ai.providers.provider_factory import get_recipe_provider
from app.core.config import settings
from app.core.config import Settings
from app.models import Ingredient, IngredientAlias
from app.schemas.generation import GenerationRequest, RecipeDraft
from app.services.recipe_generation_service import RecipeGenerationService


@pytest.fixture
def catalog_session():
    """Small SQLite catalog fixture for unit-level normalization/validation tests."""
    engine = create_engine("sqlite:///:memory:")
    Ingredient.__table__.create(engine)
    IngredientAlias.__table__.create(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def make_draft(**overrides):
    data = {
        "recipe_name": "Vegetable rice", "description": "Quick rice with vegetables", "cuisine": "Chinese",
        "meal_type": "main", "difficulty": "easy", "servings": 2, "preparation_time": 10,
        "cooking_time": 15, "total_time": 25,
        "ingredients": [{"name": "tomatoes", "quantity": 1, "unit": "cup"}, {"name": "rice", "quantity": 2, "unit": "cups"}],
        "instructions": [{"step": 1, "title": "Cook", "description": "Cook the rice and vegetables.", "duration_minutes": 15}],
    }
    data.update(overrides)
    return RecipeDraft.model_validate(data)


def test_generation_request_validates_inputs_and_diet_values():
    request = GenerationRequest(ingredients=[" tomato "], cuisine=" Thai ", servings=4, dietary_preferences=["vegan"])
    assert request.ingredients == ["tomato"]
    assert request.cuisine == "Thai"
    with pytest.raises(ValidationError):
        GenerationRequest(ingredients=[], servings=2)
    with pytest.raises(ValidationError):
        GenerationRequest(ingredients=["tomato"], dietary_preferences=["raw"])


def test_structured_draft_rejects_inconsistent_times_and_steps():
    with pytest.raises(ValidationError):
        make_draft(total_time=30)
    with pytest.raises(ValidationError):
        make_draft(instructions=[{"step": 2, "title": "Cook", "description": "Cook."}])


def test_gemini_schema_projection_omits_sdk_unsupported_keywords_without_weakening_local_validation():
    from app.ai.providers.gemini_provider import _gemini_json_schema
    schema = _gemini_json_schema(RecipeDraft.model_json_schema())
    def keys(node):
        if isinstance(node, dict):
            return set(node).union(*(keys(value) for value in node.values()))
        if isinstance(node, list):
            return set().union(*(keys(value) for value in node)) if node else set()
        return set()
    assert "exclusiveMinimum" not in keys(schema)
    # Bounds make Gemini reject the schema as too complex; they are enforced locally instead.
    assert not keys(schema) & {"minItems", "maxItems", "minimum", "maximum"}
    assert "default" not in keys(schema)
    assert set(schema["properties"]) == set(RecipeDraft.model_json_schema()["properties"])
    assert "recipe_name" in schema["required"]
    assert "name" in schema["$defs"]["DraftIngredient"]["properties"]
    assert "title" in schema["$defs"]["DraftStep"]["properties"]
    with pytest.raises(ValidationError):
        make_draft(ingredients=[{"name": "tomato", "quantity": 0}])


def test_gemini_sdk_schema_configuration_error_is_distinguished_from_bad_model_output():
    from google.genai import types
    with pytest.raises(ValidationError) as caught:
        types.Schema.model_validate({"type": "number", "exclusiveMinimum": 0})
    assert validation_error_category(caught.value) == "provider_request_schema"


def test_provider_factory_selects_only_configured_provider(monkeypatch):
    class DummyProvider:
        provider_name = "gemini"
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr("app.ai.providers.gemini_provider.GeminiRecipeProvider", DummyProvider)
    assert isinstance(get_recipe_provider(), DummyProvider)


def test_provider_factory_rejects_unknown_provider(monkeypatch):
    from app.ai.providers.base import ProviderError
    monkeypatch.setattr(settings, "LLM_PROVIDER", "both")
    with pytest.raises(ProviderError):
        get_recipe_provider()


def test_provider_factory_reports_missing_configured_key(monkeypatch):
    from app.ai.providers.base import ProviderError
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    with pytest.raises(ProviderError, match="GEMINI_API_KEY"):
        get_recipe_provider()


def test_default_provider_timeout_leaves_response_time_before_frontend_deadline():
    test_settings = Settings(_env_file=None)
    assert test_settings.LLM_REQUEST_TIMEOUT_SECONDS == 110


@pytest.mark.parametrize(("error", "expected"), [
    (TimeoutError("timed out"), "provider_timeout"),
    (ConnectionError("connection refused"), "provider_network"),
    (type("Unauthorized", (Exception,), {"status_code": 401})("unauthorized"), "provider_authentication"),
    (type("QuotaError", (Exception,), {"status_code": 429})("quota exceeded"), "provider_quota"),
    (type("TooManyRequests", (Exception,), {"status_code": 429})("slow down"), "provider_rate_limit"),
    (type("MissingModel", (Exception,), {"status_code": 404})("not found"), "provider_model_configuration"),
    (RuntimeError("503 UNAVAILABLE. model is experiencing high demand"), "provider_upstream"),
])
def test_provider_error_classification(error, expected):
    category, _, _ = classify_provider_exception(error)
    assert category == expected


def test_availability_is_recalculated_and_unknown_is_preserved(catalog_session):
    tomato = Ingredient(canonical_name="tomato", category="vegetable")
    rice = Ingredient(canonical_name="rice", category="grain")
    catalog_session.add_all([tomato, rice])
    catalog_session.flush()
    catalog_session.add(IngredientAlias(ingredient_id=tomato.id, alias="tomatoes"))
    catalog_session.commit()
    request = GenerationRequest(ingredients=["tomato"], cuisine="Chinese")
    _, items, _ = validate_and_annotate(catalog_session, request, make_draft())
    assert items[0]["status"] == "available"
    assert items[1]["status"] == "missing"
    unknown = make_draft(ingredients=[{"name": "xyzabc"}], instructions=[{"step": 1, "title": "Cook", "description": "Cook gently until tender."}])
    _, items, _ = validate_and_annotate(catalog_session, request, unknown)
    assert items[0]["status"] == "unknown"


def test_wrong_cuisine_and_time_are_rejected(catalog_session):
    catalog_session.add(Ingredient(canonical_name="tomato", category="vegetable"))
    catalog_session.commit()
    request = GenerationRequest(ingredients=["tomato"], cuisine="Italian", max_cooking_time=10)
    with pytest.raises(RecipeValidationError, match="cuisine"):
        validate_and_annotate(catalog_session, request, make_draft())


def test_known_allergen_and_unknown_diet_composition_rejected(catalog_session):
    peanut = Ingredient(canonical_name="peanut", category="protein")
    catalog_session.add_all([peanut, Ingredient(canonical_name="tomato", category="vegetable")])
    catalog_session.commit()
    request = GenerationRequest(ingredients=["tomato"], allergies=["peanut"])
    with pytest.raises(RecipeValidationError, match="allergen"):
        validate_and_annotate(catalog_session, request, make_draft(ingredients=[{"name": "peanut"}]))
    excluded_request = GenerationRequest(ingredients=["tomato"], excluded_ingredients=["peanut"])
    with pytest.raises(RecipeValidationError, match="excluded"):
        validate_and_annotate(catalog_session, excluded_request, make_draft(ingredients=[{"name": "peanut"}]))
    catalog_session.add(Ingredient(canonical_name="unclassified", category="other"))
    catalog_session.commit()
    vegan_request = GenerationRequest(ingredients=["tomato"], dietary_preferences=["vegan"])
    with pytest.raises(RecipeValidationError, match="Cannot verify"):
        validate_and_annotate(catalog_session, vegan_request, make_draft(ingredients=[{"name": "unclassified"}]))


def test_cuisine_filtered_retrieval_returns_only_matching_rows(catalog_session, monkeypatch):
    from app.ai.rag import retriever
    catalog_session.add(Ingredient(canonical_name="rice", category="grain"))
    peanut = Ingredient(canonical_name="peanut", category="protein")
    catalog_session.add(peanut)
    catalog_session.commit()
    peanut_link = SimpleNamespace(ingredient=peanut, ingredient_id=peanut.id, quantity=None, unit=None, is_optional=False)
    chinese = SimpleNamespace(id=uuid4(), name="Chinese rice", cuisine="Chinese", dietary_tags={"vegetarian": True},
                              ingredients=[peanut_link], steps=[], preparation_time=10, cooking_time=15)
    italian = SimpleNamespace(id=uuid4(), name="Italian rice", cuisine="Italian", dietary_tags={"vegetarian": True},
                              ingredients=[], steps=[], preparation_time=10, cooking_time=15)
    monkeypatch.setattr(retriever, "semantic_search", lambda *args, **kwargs: [(chinese, 0.8), (italian, 0.9)])
    result = retriever.retrieve_references(catalog_session, GenerationRequest(ingredients=["rice"], cuisine="Chinese"))
    assert [item["name"] for item in result] == ["Chinese rice"]
    blocked = retriever.retrieve_references(catalog_session, GenerationRequest(ingredients=["rice"], cuisine="Chinese", allergies=["peanut"]))
    assert blocked == []


def test_provider_result_tracks_usage_shape():
    draft = make_draft()
    result = ProviderResult(draft, "openai", "test-model", 15, 30)
    assert result.input_tokens == 15
    assert result.output_tokens == 30


@pytest.mark.asyncio
async def test_gemini_adapter_uses_structured_output_without_network(monkeypatch):
    from app.ai.providers import gemini_provider
    response_text = make_draft().model_dump_json()
    fake_client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=__import__("unittest.mock", fromlist=["AsyncMock"]).AsyncMock(return_value=SimpleNamespace(text=response_text)))))
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "unit-test-key")
    monkeypatch.setattr(gemini_provider.genai, "Client", lambda **kwargs: fake_client)
    result = await gemini_provider.GeminiRecipeProvider().generate("system", "request")
    assert result.provider == "gemini"
    assert result.draft.recipe_name == "Vegetable rice"
    fake_client.aio.models.generate_content.assert_awaited_once()
    config = fake_client.aio.models.generate_content.await_args.kwargs["config"]
    assert config.response_json_schema is not None
    assert config.response_schema is None


@pytest.mark.asyncio
async def test_openai_adapter_uses_structured_output_without_network(monkeypatch):
    from app.ai.providers import openai_provider
    fake_response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=make_draft()))],
                                    usage=SimpleNamespace(prompt_tokens=12, completion_tokens=24))
    parser = __import__("unittest.mock", fromlist=["AsyncMock"]).AsyncMock(return_value=fake_response)
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parser)))
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setattr(openai_provider, "AsyncOpenAI", lambda **kwargs: fake_client)
    result = await openai_provider.OpenAIRecipeProvider().generate("system", "request")
    assert result.provider == "openai"
    assert result.input_tokens == 12
    parser.assert_awaited_once()


@pytest.mark.asyncio
async def test_gemini_adapter_times_out_and_reports_provider_error(monkeypatch):
    import asyncio
    from app.ai.providers import gemini_provider
    from app.ai.providers.base import ProviderError
    async def slow_response(**kwargs):
        await asyncio.sleep(0.05)
        return SimpleNamespace(text="{}")
    fake_client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=slow_response)))
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "LLM_REQUEST_TIMEOUT_SECONDS", 0.001)
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", 0)
    monkeypatch.setattr(gemini_provider.genai, "Client", lambda **kwargs: fake_client)
    with pytest.raises(ProviderError) as caught:
        await gemini_provider.GeminiRecipeProvider().generate("system", "request")
    assert caught.value.category == "provider_timeout"


@pytest.mark.asyncio
async def test_gemini_missing_required_fields_logs_original_validation(monkeypatch, caplog):
    import logging
    from app.ai.providers import gemini_provider
    response = SimpleNamespace(text='{"recipe_name":"Tomato rice"}', candidates=[])
    fake_client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(
        generate_content=__import__("unittest.mock", fromlist=["AsyncMock"]).AsyncMock(return_value=response))))
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "unit-test-secret-key")
    monkeypatch.setattr(gemini_provider.genai, "Client", lambda **kwargs: fake_client)
    with caplog.at_level(logging.ERROR, logger="app.ai.providers.gemini_provider"):
        with pytest.raises(ValidationError):
            await gemini_provider.GeminiRecipeProvider().generate("system", "request")
    assert "category=recipe_schema_validation" in caplog.text
    assert "ValidationError" in caplog.text
    assert "Field required" in caplog.text
    assert "unit-test-secret-key" not in caplog.text


@pytest.mark.asyncio
async def test_repeated_provider_schema_failure_is_logged_then_translated(monkeypatch, catalog_session, caplog):
    import logging
    from app.ai.providers.base import GenerationOutputError
    import app.services.recipe_generation_service as generation_service

    catalog_session.add(Ingredient(canonical_name="tomato", category="vegetable"))
    catalog_session.commit()
    monkeypatch.setattr(generation_service, "retrieve_references", lambda *args, **kwargs: [])

    class MalformedProvider:
        provider_name = "gemini"
        model_name = "test-model"
        calls = 0
        async def generate(self, system_prompt, user_prompt, timeout_seconds=None):
            self.calls += 1
            try:
                RecipeDraft.model_validate({})
            except ValidationError as exc:
                raise exc

    provider = MalformedProvider()
    monkeypatch.setattr(generation_service, "get_recipe_provider", lambda: provider)
    with caplog.at_level(logging.ERROR, logger="app.ai.providers.base"):
        with pytest.raises(GenerationOutputError) as caught:
            await RecipeGenerationService(catalog_session).generate(GenerationRequest(ingredients=["tomato"]))
    assert provider.calls == 2
    assert caught.value.category == "recipe_schema_validation"
    assert "exception_type=ValidationError" in caplog.text
    assert "Field required" in caplog.text
    assert "traceback=" in caplog.text


def _masala_catalog(session):
    from app.database.seed import INGREDIENT_DATA

    for name, category, aliases in INGREDIENT_DATA:
        item = Ingredient(canonical_name=name, category=category)
        session.add(item)
        session.flush()
        session.add_all(IngredientAlias(ingredient_id=item.id, alias=alias) for alias in aliases)
    session.commit()


def _draft_with(names, step):
    return make_draft(
        cuisine="Indian",
        ingredients=[{"name": n, "quantity": 1, "unit": "tsp"} for n in names],
        instructions=[{"step": 1, "title": "Cook", "description": step, "duration_minutes": 10}],
    )


@pytest.mark.parametrize(("listed", "step"), [
    (["garlic", "onion"], "Peel 3 garlic cloves and fry them with the onion."),       # 'cloves' is also a spice
    (["garlic", "onion"], "Crush a clove of garlic and add the onion."),
    (["cumin powder", "onion"], "Stir the cumin powder into the onion."),            # 'cumin' is a different ingredient
    (["red chili powder", "onion"], "Add red chili powder to the onion."),           # 'red chili' is a different ingredient
    (["coriander powder", "onion"], "Add coriander powder and the onion."),
    (["onion", "salt"], "Season with salt and pepper and cook the onion."),                  # 'pepper' must not demand capsicum
])
def test_method_check_ignores_longer_listed_names_and_garlic_cloves(catalog_session, listed, step):
    _masala_catalog(catalog_session)
    request = GenerationRequest(ingredients=listed, cuisine="Indian")
    validate_and_annotate(catalog_session, request, _draft_with(listed, step))  # must not raise


def test_method_check_still_catches_a_genuinely_missing_ingredient(catalog_session):
    _masala_catalog(catalog_session)
    request = GenerationRequest(ingredients=["onion"], cuisine="Indian")
    with pytest.raises(RecipeValidationError, match="cumin"):
        validate_and_annotate(catalog_session, request, _draft_with(["cumin powder", "onion"], "Toast the cumin, then add the onion."))
    with pytest.raises(RecipeValidationError, match="cloves"):
        validate_and_annotate(catalog_session, request, _draft_with(["onion"], "Add 4 cloves and the onion."))  # the spice, not garlic


def test_vegan_accepts_tamarind_and_masalas_but_not_ghee(catalog_session):
    _masala_catalog(catalog_session)
    ok = GenerationRequest(ingredients=["tamarind"], cuisine="Indian", dietary_preferences=["vegan"])
    validate_and_annotate(catalog_session, ok, _draft_with(["tamarind", "garam masala", "turmeric"], "Simmer everything."))
    with pytest.raises(RecipeValidationError, match="vegan"):
        validate_and_annotate(catalog_session, ok, _draft_with(["ghee", "tamarind"], "Simmer everything."))


def test_gluten_free_does_not_trust_asafoetida(catalog_session):
    _masala_catalog(catalog_session)
    request = GenerationRequest(ingredients=["turmeric"], cuisine="Indian", dietary_preferences=["gluten_free"])
    validate_and_annotate(catalog_session, request, _draft_with(["turmeric", "cumin"], "Simmer."))
    with pytest.raises(RecipeValidationError, match="gluten_free"):  # commonly cut with wheat flour
        validate_and_annotate(catalog_session, request, _draft_with(["turmeric", "hing"], "Simmer."))


@pytest.mark.parametrize("diet", ["vegetarian", "egg_free", "gluten_free"])
def test_paneer_is_accepted_for_diets_it_satisfies(catalog_session, diet):
    _masala_catalog(catalog_session)  # paneer is catalogued as "protein", not "dairy"
    request = GenerationRequest(ingredients=["paneer", "tomato"], cuisine="Indian", dietary_preferences=[diet])
    validate_and_annotate(catalog_session, request, _draft_with(["paneer", "tomato", "garam masala"], "Simmer."))


@pytest.mark.parametrize("diet", ["vegan", "dairy_free"])
def test_paneer_is_still_rejected_for_vegan_and_dairy_free(catalog_session, diet):
    _masala_catalog(catalog_session)
    request = GenerationRequest(ingredients=["paneer", "tomato"], cuisine="Indian", dietary_preferences=[diet])
    with pytest.raises(RecipeValidationError, match=diet):
        validate_and_annotate(catalog_session, request, _draft_with(["paneer", "tomato"], "Simmer."))
