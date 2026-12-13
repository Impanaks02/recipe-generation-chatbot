from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.providers.base import ProviderResult
from app.models import GeneratedRecipe, User
from app.schemas.generation import RecipeDraft


def _draft(name: str) -> RecipeDraft:
    return RecipeDraft.model_validate({
        "recipe_name": name, "description": "A test recipe.", "cuisine": "Indian", "meal_type": "main",
        "difficulty": "easy", "servings": 2, "preparation_time": 5, "cooking_time": 10, "total_time": 15,
        "ingredients": [{"name": "tomato", "quantity": 2, "unit": "pieces"}],
        "instructions": [{"step": 1, "title": "Cook", "description": "Cook the tomato.", "duration_minutes": 10}],
    })


class FakeProvider:
    provider_name, model_name = "fake", "fake-1"

    def __init__(self) -> None:
        self.count = 0

    async def generate(self, system_prompt, user_prompt, timeout_seconds=None):
        self.count += 1
        return ProviderResult(_draft(f"Recipe {self.count}"), "fake", "fake-1")


@pytest.fixture(autouse=True)
def fake_llm(monkeypatch):
    provider = FakeProvider()
    monkeypatch.setattr("app.services.recipe_generation_service.get_recipe_provider", lambda: provider)
    # no per-minute throttling in these tests
    from app.core import rate_limit
    from redis.exceptions import RedisError

    def no_redis():
        raise RedisError("off")

    monkeypatch.setattr(rate_limit, "get_redis_client", no_redis)
    monkeypatch.setattr("app.core.config.settings.GENERATION_RATE_LIMIT_PER_MINUTE", 1000)
    rate_limit._local_events.clear()
    return provider


def _signup(client: TestClient, email: str) -> None:
    assert client.post("/api/auth/signup", json={"name": "H", "email": email, "password": "password123"}).status_code == 201


def _generate(client: TestClient) -> dict:
    r = client.post("/api/recipes/generate", json={"ingredients": ["tomato"], "servings": 2})
    assert r.status_code == 200, r.text
    return r.json()


def test_history_requires_auth(client: TestClient) -> None:
    assert client.get("/api/recipes/generated").status_code == 401
    assert client.delete("/api/recipes/generated/00000000-0000-0000-0000-000000000000").status_code == 401


def test_generation_is_saved_to_the_signed_in_user_and_listed_newest_first(client: TestClient, db_session: Session) -> None:
    _signup(client, "h@example.com")
    first, second = _generate(client), _generate(client)
    row = db_session.get(GeneratedRecipe, first["generation_id"])
    assert row.user_id == db_session.query(User).one().id
    page = client.get("/api/recipes/generated").json()
    assert page["total"] == 2
    assert [i["recipe_name"] for i in page["items"]] == [second["recipe_name"], first["recipe_name"]]
    assert page["items"][0]["ingredient_names"] == ["tomato"] and page["items"][0]["refined"] is False
    paged = client.get("/api/recipes/generated", params={"limit": 1, "offset": 1}).json()
    assert paged["total"] == 2 and [i["generation_id"] for i in paged["items"]] == [first["generation_id"]]
    assert client.get("/api/recipes/generated", params={"limit": 0}).status_code == 422


def test_saved_recipes_are_private_to_their_owner(client: TestClient) -> None:
    _signup(client, "a@example.com")
    gid = _generate(client)["generation_id"]
    assert client.get(f"/api/recipes/generated/{gid}").status_code == 200
    client.post("/api/auth/logout")
    assert client.get(f"/api/recipes/generated/{gid}").status_code == 404  # signed out
    _signup(client, "b@example.com")
    assert client.get(f"/api/recipes/generated/{gid}").status_code == 404  # someone else
    assert client.get("/api/recipes/generated").json() == {"items": [], "total": 0}
    assert client.delete(f"/api/recipes/generated/{gid}").status_code == 404
    assert client.post("/api/recipes/generate/refine", json={"generation_id": gid, "instructions": "make it spicier"}).status_code == 404


def test_signed_out_generation_still_works_and_is_not_in_anyones_history(client: TestClient, db_session: Session) -> None:
    gid = _generate(client)["generation_id"]
    assert db_session.get(GeneratedRecipe, gid).user_id is None
    assert client.get(f"/api/recipes/generated/{gid}").status_code == 200  # readable by its id, as before
    _signup(client, "c@example.com")
    assert client.get("/api/recipes/generated").json()["total"] == 0


def test_owner_can_delete_and_refine(client: TestClient) -> None:
    _signup(client, "d@example.com")
    gid = _generate(client)["generation_id"]
    refined = client.post("/api/recipes/generate/refine", json={"generation_id": gid, "instructions": "make it spicier"})
    assert refined.status_code == 200
    page = client.get("/api/recipes/generated").json()
    assert page["total"] == 2
    assert page["items"][0]["refined"] is True and page["items"][1]["refined"] is False  # refinement is its own history entry
    assert client.delete(f"/api/recipes/generated/{gid}").status_code == 204
    assert client.get(f"/api/recipes/generated/{gid}").status_code == 404
    assert client.get("/api/recipes/generated").json()["total"] == 1
