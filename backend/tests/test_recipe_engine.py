from __future__ import annotations

import json
import csv
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data_ingestion.csv_loader import load_csv
from app.data_ingestion.dataset_validator import validate_records
from app.data_ingestion.embedding_service import generate_recipe_embeddings, semantic_search
from app.data_ingestion.embeddings import EmbeddingUnavailable
from app.data_ingestion.ingredient_parser import parse_ingredient
from app.data_ingestion.ingestion_service import import_records, load_dataset, read_dataset_metadata
from app.data_ingestion.json_loader import load_json, load_jsonl
from app.models import (
    DatasetIngestionRun, Ingredient, IngredientAlias, Recipe, RecipeEmbedding,
    RecipeIngredient, RecipeStep, UnmatchedRecipeIngredient,
)
from app.services.ingredient_normalizer import IngredientNormalizer
from app.services.recipe_recommendation import RecipeRecommendationService


def add_ingredient(db: Session, name: str, category: str = "other", aliases=()) -> Ingredient:
    ingredient = Ingredient(canonical_name=name, category=category)
    db.add(ingredient); db.flush()
    for alias in aliases:
        db.add(IngredientAlias(ingredient_id=ingredient.id, alias=alias))
    db.flush()
    return ingredient


@pytest.mark.parametrize(("text", "quantity", "unit", "name", "prep"), [
    ("1 1/2 cups tomatoes, chopped", Decimal("1.5"), "cup", "tomatoes", "chopped"),
    ("3 cloves garlic, minced", Decimal("3"), "clove", "garlic", "minced"),
    ("1/2 teaspoon turmeric powder", Decimal("0.5"), "teaspoon", "turmeric powder", None),
    ("1 small head cauliflower", Decimal("1"), "head", "cauliflower", "small"),
    ("2 cups cooked chickpeas", Decimal("2"), "cup", "chickpeas", "cooked"),
    ("1 green chili (optional)", Decimal("1"), None, "green chili", None),
])
def test_quantity_parser_preserves_raw_and_parses_only_present_values(text, quantity, unit, name, prep) -> None:
    result = parse_ingredient(text)
    assert result.original_description == text
    assert result.quantity == quantity
    assert result.unit == unit
    assert result.parsed_name == name
    assert result.preparation_note == prep
    assert result.is_optional is ("optional" in text)


def test_normalizer_aliases_plural_punctuation_and_culinary_distinctions(db_session: Session) -> None:
    tomato = add_ingredient(db_session, "tomato", "vegetable")
    capsicum = add_ingredient(db_session, "capsicum", "vegetable", ["bell pepper", "green pepper"])
    brinjal = add_ingredient(db_session, "brinjal", "vegetable", ["eggplant", "aubergine"])
    leaves = add_ingredient(db_session, "coriander leaves", "herb", ["cilantro"])
    seeds = add_ingredient(db_session, "coriander seeds", "spice")
    spring_onion = add_ingredient(db_session, "spring onion", "vegetable", ["scallion"])
    red_chili = add_ingredient(db_session, "red chili", "vegetable", ["red chilli"])
    green_chili = add_ingredient(db_session, "green chili", "vegetable", ["green chilli"])
    milk = add_ingredient(db_session, "milk", "dairy")
    coconut_milk = add_ingredient(db_session, "coconut milk", "other")
    chickpeas = add_ingredient(db_session, "chickpeas", "protein", ["garbanzo beans"])
    db_session.flush()
    normalizer = IngredientNormalizer(db_session)
    assert normalizer.normalize(" TOMATOES! ").ingredient_id == tomato.id
    assert normalizer.normalize("Green pepper").ingredient_id == capsicum.id
    assert normalizer.normalize("aubergine").ingredient_id == brinjal.id
    assert normalizer.normalize("cilantro").ingredient_id == leaves.id
    assert normalizer.normalize("coriander seed").ingredient_id == seeds.id
    assert normalizer.normalize("scallions").ingredient_id == spring_onion.id
    assert normalizer.normalize("red chilli").ingredient_id == red_chili.id
    assert normalizer.normalize("green chili").ingredient_id == green_chili.id
    assert normalizer.normalize("milk").ingredient_id == milk.id
    assert normalizer.normalize("coconut milk").ingredient_id == coconut_milk.id
    assert normalizer.normalize("garbanzo beans").ingredient_id == chickpeas.id
    assert normalizer.normalize("unlisted leafy item").unresolved


def test_csv_json_jsonl_loaders_and_dataset_validation(tmp_path) -> None:
    csv_path = tmp_path / "recipes.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["name", "ingredients", "instructions"])
        writer.writerow(["Tomato Bowl", '["1 tomato", "1 onion"]', "Cook and serve."])
    csv_rows = load_csv(str(csv_path))
    assert len(csv_rows) == 1
    json_path = tmp_path / "recipes.json"
    json_path.write_text(json.dumps({"metadata": {"dataset_name": "Licensed local source", "license": "CC-BY", "attribution": "Dataset authors"}, "recipes": [{"name": "Soup", "ingredients": ["1 carrot"], "steps": ["Cook"]}]}), encoding="utf-8")
    jsonl_path = tmp_path / "recipes.jsonl"
    jsonl_path.write_text('{"name":"Rice","ingredients":["1 cup rice"],"steps":["Cook"]}\n', encoding="utf-8")
    assert len(load_json(str(json_path))) == 1
    assert len(load_jsonl(str(jsonl_path))) == 1
    assert load_dataset(str(jsonl_path))[0] == "jsonl"
    assert read_dataset_metadata(str(json_path))["license"] == "CC-BY"
    validation = validate_records([
        {"name": "Good", "ingredients": ["1 cup rice"], "instructions": ["Cook"]},
        {"name": "Bad", "ingredients": [], "instructions": []},
        {"name": "Negative time", "ingredients": ["salt"], "instructions": ["Cook"], "prep_time": -1},
    ])
    assert len(validation.valid_records) == 1
    assert len(validation.issues) == 2


def test_import_skips_duplicates_and_preserves_unmatched_for_correction(db_session: Session, client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    add_ingredient(db_session, "tomato", "vegetable")
    add_ingredient(db_session, "rice", "grain")
    turmeric = add_ingredient(db_session, "turmeric", "spice", ["turmeric powder"])
    dataset = tmp_path / "import.json"
    dataset.write_text(json.dumps({"recipes": [
        {"id": "source-1", "name": "Tomato Rice", "ingredients": ["2 tomatoes", "1/2 cup rice"], "steps": ["Cook rice."]},
        {"id": "source-2", "name": " tomato-rice! ", "ingredients": ["2 tomato", "0.5 cups rice"], "steps": ["Cook rice."]},
        {"name": "Review Bowl", "ingredients": ["2 bunches unlisted herb (optional)", "1/2 teaspoon turmeric powder"], "steps": ["Cook gently."]},
    ]}), encoding="utf-8")
    source_metadata = {"dataset_name": "Test recipes", "license": "CC-BY", "attribution": "Test author"}
    report = import_records(str(dataset), "json", session=db_session, dataset_metadata=source_metadata)
    assert report["imported"] == 2
    assert report["skipped_duplicates"] == 1
    assert report["unmatched_ingredients"] == 1
    review = db_session.scalar(select(UnmatchedRecipeIngredient).where(UnmatchedRecipeIngredient.review_status == "pending"))
    assert review is not None
    assert review.original_description == "2 bunches unlisted herb (optional)"
    assert review.quantity == Decimal("2") and review.unit == "bunch" and review.is_optional
    matched_recipe = db_session.scalar(select(Recipe).where(Recipe.name == "Tomato Rice"))
    assert matched_recipe is not None
    assert {(row.ingredient.canonical_name, row.quantity, row.unit) for row in matched_recipe.ingredients} == {
        ("tomato", Decimal("2.000"), None), ("rice", Decimal("0.500"), "cup")
    }
    ingestion_run = db_session.scalar(select(DatasetIngestionRun))
    assert ingestion_run is not None and ingestion_run.report["dataset_metadata"] == source_metadata

    mystery = add_ingredient(db_session, "unlisted herb", "herb")
    monkeypatch.setattr("app.api.ingestion_admin.settings.ADMIN_API_KEY", "test-admin-key")
    unauthorized = client.get("/api/admin/ingestion/status")
    assert unauthorized.status_code == 403
    status = client.get("/api/admin/ingestion/status", headers={"X-Admin-Api-Key": "test-admin-key"})
    assert status.status_code == 200 and status.json()["pending_unmatched_ingredients"] == 1
    corrected = client.post(
        f"/api/admin/ingestion/unmatched/{review.id}/correct",
        headers={"X-Admin-Api-Key": "test-admin-key"},
        json={"ingredient_id": mystery.id},
    )
    assert corrected.status_code == 200
    db_session.refresh(review)
    assert review.review_status == "resolved" and review.corrected_ingredient_id == mystery.id
    corrected_row = db_session.scalar(select(RecipeIngredient).where(RecipeIngredient.ingredient_id == mystery.id))
    assert corrected_row is not None and corrected_row.original_description == review.original_description
    assert turmeric.id != mystery.id


def test_recommendation_coverage_optional_missing_and_conservative_diet_filters(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.services.recipe_recommendation as recommendation_module
    tomato = add_ingredient(db_session, "tomato", "vegetable")
    onion = add_ingredient(db_session, "onion", "vegetable")
    potato = add_ingredient(db_session, "potato", "vegetable")
    cauliflower = add_ingredient(db_session, "cauliflower", "vegetable")
    coriander = add_ingredient(db_session, "coriander leaves", "herb")
    peanuts = add_ingredient(db_session, "peanuts", "protein")
    recipe = Recipe(name="Aloo Gobi", cuisine="Indian", meal_type="main", preparation_time=15,
                    dietary_tags={"vegetarian": True, "vegan": True, "gluten_free": True})
    recipe.ingredients.extend([
        RecipeIngredient(ingredient=potato, quantity=2, unit="piece"),
        RecipeIngredient(ingredient=onion, quantity=1, unit="piece"),
        RecipeIngredient(ingredient=cauliflower, quantity=1, unit="head"),
        RecipeIngredient(ingredient=coriander, quantity=1, unit="bunch", is_optional=True),
    ])
    unsafe = Recipe(name="Peanut Curry", preparation_time=10, dietary_tags={"vegetarian": True, "vegan": True})
    unsafe.ingredients.append(RecipeIngredient(ingredient=peanuts, quantity=1, unit="cup"))
    unknown_diet = Recipe(name="Unknown Diet Recipe", dietary_tags={"vegetarian": True})
    unknown_diet.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
    db_session.add_all([recipe, unsafe, unknown_diet]); db_session.flush()
    monkeypatch.setattr(recommendation_module, "semantic_search", lambda *args, **kwargs: [])
    service = RecipeRecommendationService(db_session)
    results, warnings, semantic_available = service.recommend(
        ["potatoes", "onions", "tomatoes"], dietary_preferences=["vegan"], cuisine_preference="Indian", limit=10
    )
    assert not semantic_available and warnings
    match = next(result for result in results if result.recipe.name == "Aloo Gobi")
    assert match.ingredient_coverage == pytest.approx(2 / 3)
    assert match.total_required_ingredients == 3
    assert match.matched_ingredients == ["onion", "potato"]
    assert match.missing_ingredients == ["cauliflower"]
    assert match.optional_missing_ingredients == ["coriander leaves"]
    assert "You have onion, potato" in match.recommendation_reason
    assert all(item.recipe.name != "Unknown Diet Recipe" for item in results)
    allergy_results, _, _ = service.recommend(["tomato"], allergies=["peanuts"])
    assert all(item.recipe.name != "Peanut Curry" for item in allergy_results)
    unresolved_allergy, allergy_warnings, _ = service.recommend(["tomato"], allergies=["unknown allergen"])
    assert unresolved_allergy == [] and allergy_warnings


def test_recommendation_excludes_zero_coverage_by_default_and_supports_explicit_opt_in(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.services.recipe_recommendation as recommendation_module

    tomato = add_ingredient(db_session, "tomato", "vegetable")
    onion = add_ingredient(db_session, "onion", "vegetable")
    matching = Recipe(name="Tomato Dish")
    matching.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
    unrelated = Recipe(name="Onion Dish")
    unrelated.ingredients.append(RecipeIngredient(ingredient=onion, quantity=1, unit="piece"))
    db_session.add_all([matching, unrelated])
    db_session.flush()
    monkeypatch.setattr(recommendation_module, "semantic_search", lambda *args, **kwargs: [])
    service = RecipeRecommendationService(db_session)

    default_results, _, _ = service.recommend(["tomato"])
    opt_in_results, _, _ = service.recommend(["tomato"], include_zero_coverage=True)

    assert [result.recipe.name for result in default_results] == ["Tomato Dish"]
    assert {result.recipe.name for result in opt_in_results} == {"Tomato Dish", "Onion Dish"}
    assert next(result for result in opt_in_results if result.recipe.name == "Onion Dish").ingredient_coverage == 0


def test_recommendation_minimum_coverage_can_be_configured_per_request(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.services.recipe_recommendation as recommendation_module

    tomato = add_ingredient(db_session, "tomato", "vegetable")
    onion = add_ingredient(db_session, "onion", "vegetable")
    potato = add_ingredient(db_session, "potato", "vegetable")
    high = Recipe(name="Higher Coverage")
    high.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
    low = Recipe(name="Lower Coverage")
    low.ingredients.extend([
        RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"),
        RecipeIngredient(ingredient=onion, quantity=1, unit="piece"),
        RecipeIngredient(ingredient=potato, quantity=1, unit="piece"),
    ])
    db_session.add_all([high, low])
    db_session.flush()
    monkeypatch.setattr(recommendation_module, "semantic_search", lambda *args, **kwargs: [])

    results, _, _ = RecipeRecommendationService(db_session).recommend(
        ["tomato", "onion"], min_ingredient_coverage=0.75
    )

    assert [result.recipe.name for result in results] == ["Higher Coverage"]


def test_recommendation_orders_by_coverage_then_matched_count_and_explains_score(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.services.recipe_recommendation as recommendation_module

    tomato = add_ingredient(db_session, "tomato", "vegetable")
    onion = add_ingredient(db_session, "onion", "vegetable")
    potato = add_ingredient(db_session, "potato", "vegetable")
    one_match = Recipe(name="One Match", cuisine="Indian", meal_type="main", preparation_time=20)
    one_match.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
    two_matches = Recipe(name="Two Matches", cuisine="Indian", meal_type="main", preparation_time=10)
    two_matches.ingredients.extend([
        RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"),
        RecipeIngredient(ingredient=onion, quantity=1, unit="piece"),
    ])
    lower_coverage = Recipe(name="Lower Coverage", cuisine="Indian", meal_type="main", preparation_time=15)
    lower_coverage.ingredients.extend([
        RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"),
        RecipeIngredient(ingredient=onion, quantity=1, unit="piece"),
        RecipeIngredient(ingredient=potato, quantity=1, unit="piece"),
    ])
    db_session.add_all([one_match, two_matches, lower_coverage])
    db_session.flush()
    monkeypatch.setattr(
        recommendation_module,
        "semantic_search",
        lambda *args, **kwargs: [(one_match, 1.0), (lower_coverage, 1.0), (two_matches, 0.0)],
    )

    results, _, _ = RecipeRecommendationService(db_session).recommend(
        ["tomato", "onion"], cuisine_preference="Indian", meal_type_preference="main", max_preparation_time=30
    )

    assert [result.recipe.name for result in results] == ["Two Matches", "One Match", "Lower Coverage"]
    assert "ingredient coverage 100%" in results[0].ranking_explanation
    assert "matched required ingredient count (2)" in results[0].ranking_explanation
    assert "semantic similarity" in results[0].ranking_explanation
    assert "preference match" in results[0].ranking_explanation
    assert "prep-time suitability" in results[0].ranking_explanation


def test_incomplete_dietary_metadata_is_unknown_and_excluded_from_hard_filter(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.services.recipe_recommendation as recommendation_module

    tomato = add_ingredient(db_session, "tomato", "vegetable")
    verified = Recipe(name="Verified Vegan", dietary_tags={"vegan": True})
    verified.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
    unknown = Recipe(name="Unknown Vegan Status", dietary_tags={"vegan": None})
    unknown.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
    violating = Recipe(name="Not Vegan", dietary_tags={"vegan": False})
    violating.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
    db_session.add_all([verified, unknown, violating])
    db_session.flush()
    monkeypatch.setattr(recommendation_module, "semantic_search", lambda *args, **kwargs: [])

    results, warnings, _ = RecipeRecommendationService(db_session).recommend(
        ["tomato"], dietary_preferences=["vegan"]
    )

    assert [result.recipe.name for result in results] == ["Verified Vegan"]
    assert any("dietary compatibility is unknown" in warning for warning in warnings)


def test_recommendation_api_accepts_zero_coverage_opt_in_and_returns_ranking_explanation(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.services.recipe_recommendation as recommendation_module

    tomato = add_ingredient(db_session, "tomato", "vegetable")
    onion = add_ingredient(db_session, "onion", "vegetable")
    matching = Recipe(name="Matching API Recipe")
    matching.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
    zero_coverage = Recipe(name="Zero Coverage API Recipe")
    zero_coverage.ingredients.append(RecipeIngredient(ingredient=onion, quantity=1, unit="piece"))
    db_session.add_all([matching, zero_coverage])
    db_session.flush()
    monkeypatch.setattr(recommendation_module, "semantic_search", lambda *args, **kwargs: [])

    default_response = client.post("/api/recipes/recommend", json={"ingredients": ["tomato"]})
    opt_in_response = client.post(
        "/api/recipes/recommend",
        json={"ingredients": ["tomato"], "include_zero_coverage": True, "min_ingredient_coverage": 0.5},
    )

    assert default_response.status_code == 200
    assert [item["recipe_name"] for item in default_response.json()["recommendations"]] == ["Matching API Recipe"]
    assert opt_in_response.status_code == 200
    opt_in_names = {item["recipe_name"] for item in opt_in_response.json()["recommendations"]}
    assert opt_in_names == {"Matching API Recipe", "Zero Coverage API Recipe"}
    assert opt_in_response.json()["recommendations"][0]["ranking_explanation"]
    tags = opt_in_response.json()["recommendations"][0]["dietary_tags"]
    assert tags["vegan"] is None
    assert tags["gluten_free"] is None


def test_phase4_curated_seed_preserves_unspecified_cooking_fat_and_dietary_unknowns() -> None:
    from pathlib import Path
    from app.database.seed import RECIPES as PHASE2_RECIPES

    curated_path = Path(__file__).resolve().parents[2] / "datasets" / "curated" / "recipes.json"
    records = load_json(str(curated_path))
    assert len(records) == 10
    assert all(
        not any("olive oil" in str(item).lower() for item in record["ingredients"])
        for record in records
    )
    assert all(
        any(str(item).casefold() == "cooking oil" for item in record["ingredients"])
        for record in records
    )
    assert all(record.get("dietary_tags", {}).get("high_protein") is None for record in records)
    assert all(record.get("dietary_tags", {}).get("low_carb") is None for record in records)
    assert all("olive oil" not in str(recipe["items"]).lower() for recipe in PHASE2_RECIPES)
    assert all(
        any(item[0] == "cooking oil" and item[1] is None and item[2] is None for item in recipe["items"])
        for recipe in PHASE2_RECIPES
    )
    assert all(record["preparation_time"] > 0 and record["cooking_time"] > 0 for record in records)


class FixedEmbedder:
    model_name = "sentence-transformers/test-384"
    model_version = "fixed-revision"
    calls = 0
    def encode(self, texts):
        self.calls += 1
        return [[1.0] + [0.0] * 383 for _ in texts]


def test_real_embedding_workflow_is_batched_idempotent_and_semantic(db_session: Session) -> None:
    tomato = add_ingredient(db_session, "tomato", "vegetable")
    recipe = Recipe(name="Tomato Soup", description="Tomato with herbs", cuisine="Indian", meal_type="soup")
    recipe.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=2, unit="piece"))
    db_session.add(recipe); db_session.flush()
    embedder = FixedEmbedder()
    first = generate_recipe_embeddings(db_session, [recipe.id], embedder=embedder, batch_size=2)
    assert first["processed"] == 1 and embedder.calls == 1
    row = db_session.scalar(select(RecipeEmbedding).where(RecipeEmbedding.recipe_id == recipe.id))
    assert row is not None and len(row.embedding) == 384 and row.embedding_model == embedder.model_name
    second = generate_recipe_embeddings(db_session, [recipe.id], embedder=embedder, batch_size=2)
    assert second["skipped"] == 1 and embedder.calls == 1
    recipe.description = "Tomato with fresh basil"
    db_session.flush()
    refreshed = generate_recipe_embeddings(db_session, [recipe.id], embedder=embedder, batch_size=2)
    assert refreshed["processed"] == 1 and embedder.calls == 2
    results = semantic_search(db_session, "tomato soup", limit=5, embedder=embedder)
    assert results and results[0][0].id == recipe.id and results[0][1] == pytest.approx(1.0)


def test_semantic_fallback_and_recommendation_api(client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.api.recipes as recipes_api
    import app.services.recipe_recommendation as recommendation_module
    tomato = add_ingredient(db_session, "tomato", "vegetable")
    recipe = Recipe(name="Tomato Soup", description="Tomato broth", preparation_time=20, dietary_tags={"vegan": True})
    recipe.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=2, unit="piece"))
    recipe.steps.append(RecipeStep(step_number=1, instruction="Cook tomatoes."))
    db_session.add(recipe); db_session.flush()
    monkeypatch.setattr(recipes_api, "semantic_search", lambda *args, **kwargs: (_ for _ in ()).throw(EmbeddingUnavailable("model missing")))
    search = client.get("/api/recipes/search?q=tomato")
    assert search.status_code == 200 and search.json()["mode"] == "lexical_fallback"
    assert search.json()["results"][0]["similarity"] is None
    monkeypatch.setattr(recommendation_module, "semantic_search", lambda *args, **kwargs: [])
    recommendation = client.post("/api/recipes/recommend", json={"ingredients": ["tomatoes"], "dietary_preferences": ["vegan"]})
    assert recommendation.status_code == 200
    body = recommendation.json()
    assert body["recommendations"][0]["ingredient_coverage"] == 100.0
    assert body["recommendations"][0]["missing_ingredients"] == []
    assert body["recommendations"][0]["recipe_id"] == str(recipe.id)
    assert client.get(f"/api/recipes/{recipe.id}").json()["steps"][0]["instruction"] == "Cook tomatoes."
    assert client.get("/api/recipes?cuisine=Indian").status_code == 200
    assert client.post("/api/recipes/recommend", json={"ingredients": ["unknown ingredient"]}).status_code == 422


def test_cuisine_filters_are_dynamic_case_insensitive_and_never_leak_other_cuisines(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.services.recipe_recommendation as recommendation_module

    tomato = add_ingredient(db_session, "tomato", "vegetable")
    cuisines = ["Chinese", "Indian", "Italian", "Mexican", "Thai", "Japanese"]
    recipes = []
    for cuisine in cuisines:
        recipe = Recipe(name=f"{cuisine} Tomato Dish", cuisine=cuisine)
        recipe.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
        recipes.append(recipe)
    unknown = Recipe(name="Unspecified Cuisine Dish", cuisine=None)
    unknown.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
    recipes.append(unknown)
    db_session.add_all(recipes)
    db_session.flush()
    # Deliberately return every recipe from the semantic layer; the service must
    # enforce cuisine before allowing a semantic result into recommendations.
    monkeypatch.setattr(
        recommendation_module,
        "semantic_search",
        lambda *args, **kwargs: [(recipe, 1.0) for recipe in recipes],
    )
    service = RecipeRecommendationService(db_session)

    for cuisine in ("Chinese", "Indian", "Italian"):
        matches, _, _ = service.recommend(["tomato"], cuisine_preference=cuisine)
        assert [match.recipe.cuisine for match in matches] == [cuisine]
        response = client.post(
            "/api/recipes/recommend",
            json={"ingredients": ["tomato"], "cuisine_preference": cuisine},
        )
        assert response.status_code == 200
        assert {item["cuisine"] for item in response.json()["recommendations"]} == {cuisine}
    case_insensitive, _, _ = service.recommend(["tomato"], cuisine_preference=" cHiNeSe ")
    assert [match.recipe.cuisine for match in case_insensitive] == ["Chinese"]
    any_cuisine, _, _ = service.recommend(["tomato"], cuisine_preference="Any cuisine")
    assert {match.recipe.cuisine for match in any_cuisine} == set(cuisines) | {None}
    any_response = client.post(
        "/api/recipes/recommend",
        json={"ingredients": ["tomato"], "cuisine_preference": "Any cuisine"},
    )
    assert {item["cuisine"] for item in any_response.json()["recommendations"]} == set(cuisines) | {None}
    unknown_cuisine, warnings, _ = service.recommend(["tomato"], cuisine_preference="Klingon")
    assert unknown_cuisine == []
    assert warnings and "No recipes are available" in warnings[0]
    unknown_response = client.post(
        "/api/recipes/recommend",
        json={"ingredients": ["tomato"], "cuisine_preference": "Klingon"},
    )
    assert unknown_response.status_code == 200
    assert unknown_response.json()["recommendations"] == []

    available = client.get("/api/recipes/cuisines")
    assert available.status_code == 200
    assert available.json()["cuisines"] == sorted(cuisines)


def test_semantic_search_applies_cuisine_filter_in_database_query(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.api.recipes as recipes_api

    tomato = add_ingredient(db_session, "tomato", "vegetable")
    chinese = Recipe(name="Chinese Tomato Bowl", cuisine="Chinese")
    chinese.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
    italian = Recipe(name="Italian Tomato Bowl", cuisine="Italian")
    italian.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="piece"))
    db_session.add_all([chinese, italian])
    db_session.flush()
    embedder = FixedEmbedder()
    generate_recipe_embeddings(db_session, [chinese.id, italian.id], embedder=embedder)

    matches = semantic_search(db_session, "tomato bowl", limit=10, embedder=embedder, cuisine="Chinese")
    assert [recipe.cuisine for recipe, _ in matches] == ["Chinese"]
    assert semantic_search(db_session, "tomato bowl", cuisine="Klingon", embedder=embedder) == []
    monkeypatch.setattr(
        recipes_api,
        "semantic_search",
        lambda db, query, limit, cuisine=None: semantic_search(
            db, query, limit=limit, embedder=embedder, cuisine=cuisine
        ),
    )
    response = client.get("/api/recipes/search?q=tomato%20bowl&cuisine=Chinese")
    assert response.status_code == 200
    assert [item["recipe"]["cuisine"] for item in response.json()["results"]] == ["Chinese"]


def test_multicuisine_curated_data_is_labelled_preserves_attribution_and_uses_seeded_ingredients(
    db_session: Session,
) -> None:
    from pathlib import Path
    from app.database.seed import seed_ingredients
    from app.data_ingestion.recipe_parser import parse_recipe

    dataset_path = Path(__file__).resolve().parents[2] / "datasets" / "curated" / "recipes-multicuisine.json"
    recipes = load_json(str(dataset_path))
    metadata = read_dataset_metadata(str(dataset_path))

    assert {recipe["cuisine"] for recipe in recipes} == {"Chinese", "Italian", "Mexican", "Thai", "Japanese"}
    assert all("unverified draft" in recipe["source"] for recipe in recipes)
    assert metadata["attribution"] == "Visual Recipe Assistant project team — original development drafts"
    assert metadata["license"] == "Internal development draft; no public license assigned"
    assert all("nutrition" not in recipe and "nutrients" not in recipe for recipe in recipes)
    assert all(recipe["ingredients"] and recipe["instructions"] for recipe in recipes)
    seed_ingredients(db_session)
    normalizer = IngredientNormalizer(db_session)
    unresolved = {
        ingredient.parsed_name
        for recipe in recipes
        for ingredient in parse_recipe(recipe).ingredients
        if normalizer.normalize(ingredient.parsed_name).unresolved
    }
    assert unresolved == set()


def test_embedding_unavailable_never_creates_random_vectors(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.data_ingestion.embeddings as embeddings_module
    monkeypatch.setattr(embeddings_module.settings, "RECIPE_EMBEDDING_LOCAL_ONLY", True)
    embedder = embeddings_module.SentenceTransformerEmbedder()
    monkeypatch.setitem(__import__("sys").modules, "sentence_transformers", None)
    with pytest.raises(EmbeddingUnavailable):
        embedder.encode(["real recipe text"])
