from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Recipe


def _signup(client: TestClient, email: str = "p@example.com") -> None:
    assert client.post("/api/auth/signup", json={"name": "P", "email": email, "password": "password123"}).status_code == 201


def _recipe(db: Session, name: str = "Aloo Gobi") -> Recipe:
    recipe = Recipe(name=name, preparation_time=10, dietary_tags={"vegetarian": True})
    db.add(recipe)
    db.commit()
    return recipe


def test_profile_endpoints_require_auth(client: TestClient) -> None:
    assert client.get("/api/users/me/preferences").status_code == 401
    assert client.put("/api/users/me/preferences", json={}).status_code == 401
    assert client.get("/api/favorites").status_code == 401


def test_preferences_default_save_normalize_and_update(client: TestClient) -> None:
    _signup(client)
    assert client.get("/api/users/me/preferences").json()["allergies"] == []
    body = {"dietary_preferences": ["Vegan", " vegan ", "Gluten  Free"], "allergies": ["Peanuts", ""], "max_cooking_time": 30, "skill_level": "beginner"}
    saved = client.put("/api/users/me/preferences", json=body).json()
    assert saved["dietary_preferences"] == ["vegan", "gluten_free"]  # trimmed, lowercased, deduplicated, filter-style names
    assert saved["allergies"] == ["peanuts"]
    assert client.get("/api/users/me/preferences").json() == saved
    updated = client.put("/api/users/me/preferences", json={"allergies": ["soy"]}).json()
    assert updated["allergies"] == ["soy"] and updated["max_cooking_time"] is None  # PUT replaces


def test_preferences_validation(client: TestClient) -> None:
    _signup(client)
    assert client.put("/api/users/me/preferences", json={"skill_level": "wizard"}).status_code == 422
    assert client.put("/api/users/me/preferences", json={"max_cooking_time": 0}).status_code == 422
    assert client.put("/api/users/me/preferences", json={"dietary_preferences": ["carnivore"]}).status_code == 422


def test_preferences_are_per_user(client: TestClient) -> None:
    _signup(client, "a@example.com")
    client.put("/api/users/me/preferences", json={"allergies": ["nuts"]})
    client.post("/api/auth/logout")
    _signup(client, "b@example.com")
    assert client.get("/api/users/me/preferences").json()["allergies"] == []


def test_favorites_add_list_remove_idempotent(client: TestClient, db_session: Session) -> None:
    _signup(client)
    recipe = _recipe(db_session)
    assert client.put(f"/api/favorites/{recipe.id}").status_code == 204
    assert client.put(f"/api/favorites/{recipe.id}").status_code == 204  # idempotent, no duplicate
    listed = client.get("/api/favorites").json()
    assert [r["name"] for r in listed] == ["Aloo Gobi"]
    assert client.get("/api/favorites/ids").json() == [str(recipe.id)]
    assert client.delete(f"/api/favorites/{recipe.id}").status_code == 204
    assert client.delete(f"/api/favorites/{recipe.id}").status_code == 204  # removing twice is fine
    assert client.get("/api/favorites").json() == []


def test_favorites_unknown_recipe_and_privacy(client: TestClient, db_session: Session) -> None:
    _signup(client, "a@example.com")
    assert client.put(f"/api/favorites/{uuid.uuid4()}").status_code == 404
    recipe = _recipe(db_session)
    client.put(f"/api/favorites/{recipe.id}")
    client.post("/api/auth/logout")
    _signup(client, "b@example.com")
    assert client.get("/api/favorites").json() == []
