from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from app.core.redis import close_redis, redis_health_check
from app.models import (
    ChatMessage, ChatSession, Favorite, Ingredient, IngredientAlias, Recipe,
    RecipeEmbedding, RecipeIngredient, RecipeStep, Substitution, User, UserPreference,
)
from app.repositories.ingredient_repository import IngredientRepository
from app.repositories.recipe_repository import RecipeRepository


def test_postgres_and_pgvector_available(db_session: Session) -> None:
    assert db_session.execute(text("SELECT 1")).scalar_one() == 1
    assert db_session.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar_one_or_none()


def test_user_preference_relationship(db_session: Session) -> None:
    user = User(name="Test Cook", email="cook@example.test", password_hash="test-hash-only")
    user.preference = UserPreference(dietary_preferences={"vegetarian": True}, allergies={"peanut": True})
    db_session.add(user)
    db_session.flush()
    loaded = db_session.scalar(select(User).where(User.id == user.id))
    assert loaded is not None and loaded.preference is not None
    assert loaded.preference.dietary_preferences["vegetarian"] is True
    assert db_session.scalar(select(UserPreference).where(UserPreference.user_id == user.id)) is not None


def test_ingredient_and_alias_uniqueness(db_session: Session) -> None:
    ingredient = IngredientRepository.create(db_session, "capsicum", "vegetable")
    IngredientRepository.add_alias(db_session, ingredient, "bell pepper")
    db_session.flush()
    assert IngredientRepository.get_by_name(db_session, "capsicum") is ingredient
    assert IngredientRepository.get_by_alias(db_session, "bell pepper") is ingredient
    duplicate = IngredientAlias(ingredient_id=ingredient.id, alias="bell pepper")
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_recipe_relationships_ordering_and_embedding_dimension(db_session: Session) -> None:
    tomato = Ingredient(canonical_name="tomato", category="vegetable")
    rice = Ingredient(canonical_name="rice", category="grain")
    recipe = Recipe(name="Tomato Rice", servings=2, dietary_tags={"vegan": True})
    recipe.ingredients.extend([
        RecipeIngredient(ingredient=tomato, quantity=2, unit="pieces"),
        RecipeIngredient(ingredient=rice, quantity=1, unit="cup"),
    ])
    recipe.steps.extend([
        RecipeStep(step_number=2, instruction="Mix and serve."),
        RecipeStep(step_number=1, instruction="Cook the rice."),
    ])
    db_session.add(recipe)
    db_session.flush()
    found = RecipeRepository.get_by_id(db_session, recipe.id)
    assert found is not None
    assert [step.step_number for step in RecipeRepository.get_steps(db_session, recipe.id)] == [1, 2]
    assert len(found.ingredients) == 2
    assert RecipeEmbedding.__table__.c.embedding.type.dim == 384


def test_substitution_chat_and_favorites(db_session: Session) -> None:
    original = Ingredient(canonical_name="paneer", category="protein")
    alternative = Ingredient(canonical_name="tofu", category="protein")
    recipe = Recipe(name="Tofu Bowl", dietary_tags={})
    user = User(name="Cook", email="chat@example.test", password_hash="test-hash-only")
    session = ChatSession(title="Dinner ideas", user=user)
    session.messages.append(ChatMessage(role="user", content="What can I cook?"))
    session.messages.append(ChatMessage(role="assistant", content="Try a tofu bowl."))
    user.favorites.append(Favorite(recipe=recipe))
    db_session.add_all([original, alternative, session, user, recipe])
    db_session.flush()
    substitution = Substitution(ingredient=original, substitute=alternative, culinary_role="protein")
    db_session.add(substitution)
    db_session.flush()
    assert substitution.ingredient.canonical_name == "paneer"
    assert substitution.substitute.canonical_name == "tofu"
    assert session.messages[0].role == "user"
    duplicate = Favorite(user_id=user.id, recipe_id=recipe.id)
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_ingredient_and_recipe_apis(client: TestClient, db_session: Session) -> None:
    tomato = Ingredient(canonical_name="tomato", category="vegetable")
    recipe = Recipe(name="Tomato Rice", servings=2, dietary_tags={"vegetarian": True})
    recipe.ingredients.append(RecipeIngredient(ingredient=tomato, quantity=1, unit="cup"))
    recipe.steps.append(RecipeStep(step_number=1, instruction="Cook and serve."))
    db_session.add(recipe)
    db_session.flush()

    listed = client.get("/api/ingredients")
    assert listed.status_code == 200
    assert listed.json()[0]["canonical_name"] == "tomato"
    details = client.get(f"/api/ingredients/{tomato.id}")
    assert details.status_code == 200
    assert details.json()["aliases"] == []

    recipes = client.get("/api/recipes?ingredient_ids={}".format(tomato.id))
    assert recipes.status_code == 200
    assert recipes.json()["items"][0]["name"] == "Tomato Rice"
    recipe_detail = client.get(f"/api/recipes/{recipe.id}")
    assert recipe_detail.status_code == 200
    assert recipe_detail.json()["steps"][0]["instruction"] == "Cook and serve."
    assert client.get("/api/ingredients/999999").status_code == 404
    assert client.get(f"/api/recipes/{uuid.uuid4()}").status_code == 404


@pytest.mark.asyncio
async def test_redis_ping_is_graceful() -> None:
    assert await redis_health_check() is True
    await close_redis()


def test_health_endpoint_reports_infrastructure(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"
    assert response.json()["pgvector"] == "available"
    assert response.json()["redis"] == "connected"
