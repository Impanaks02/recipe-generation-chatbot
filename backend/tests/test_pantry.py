from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Ingredient, IngredientAlias


def _signup(client: TestClient, email: str = "pan@example.com") -> None:
    assert client.post("/api/auth/signup", json={"name": "P", "email": email, "password": "password123"}).status_code == 201


def _catalog(db: Session) -> None:
    tomato = Ingredient(canonical_name="tomato", category="vegetable")
    db.add_all([tomato, Ingredient(canonical_name="onion", category="vegetable")])
    db.flush()
    db.add(IngredientAlias(ingredient_id=tomato.id, alias="tomatoes"))
    db.commit()


def test_requires_auth(client: TestClient) -> None:
    assert client.get("/api/pantry").status_code == 401
    assert client.post("/api/pantry", json={"name": "tomato"}).status_code == 401


def test_add_normalizes_names_and_never_duplicates(client: TestClient, db_session: Session) -> None:
    _catalog(db_session)
    _signup(client)
    created = client.post("/api/pantry", json={"name": "Tomatoes", "quantity": 3, "unit": "pieces"})
    assert created.status_code == 201
    assert created.json()["name"] == "tomato" and created.json()["quantity"] == 3
    again = client.post("/api/pantry", json={"name": "tomato", "quantity": 5})
    assert again.status_code == 200 and again.json()["id"] == created.json()["id"]
    items = client.get("/api/pantry").json()
    assert len(items) == 1 and items[0]["quantity"] == 5 and items[0]["unit"] is None


def test_unknown_ingredient_and_validation(client: TestClient, db_session: Session) -> None:
    _catalog(db_session)
    _signup(client)
    assert client.post("/api/pantry", json={"name": "unobtainium"}).status_code == 422
    assert client.post("/api/pantry", json={"name": "   "}).status_code == 422
    assert client.post("/api/pantry", json={"name": "onion", "quantity": -1}).status_code == 422


def test_update_partial_and_clear(client: TestClient, db_session: Session) -> None:
    _catalog(db_session)
    _signup(client)
    item = client.post("/api/pantry", json={"name": "onion", "quantity": 2, "unit": "pieces"}).json()
    soon = (date.today() + timedelta(days=2)).isoformat()
    patched = client.patch(f"/api/pantry/{item['id']}", json={"expiry_date": soon}).json()
    assert patched["expiry_date"] == soon and patched["days_until_expiry"] == 2
    assert patched["quantity"] == 2  # untouched fields are kept
    cleared = client.patch(f"/api/pantry/{item['id']}", json={"expiry_date": None}).json()
    assert cleared["expiry_date"] is None and cleared["days_until_expiry"] is None


def test_sorted_by_expiry_then_name(client: TestClient, db_session: Session) -> None:
    _catalog(db_session)
    _signup(client)
    client.post("/api/pantry", json={"name": "tomato"})
    client.post("/api/pantry", json={"name": "onion", "expiry_date": (date.today() + timedelta(days=1)).isoformat()})
    assert [i["name"] for i in client.get("/api/pantry").json()] == ["onion", "tomato"]


def test_delete_and_privacy(client: TestClient, db_session: Session) -> None:
    _catalog(db_session)
    _signup(client, "a@example.com")
    item = client.post("/api/pantry", json={"name": "onion"}).json()
    client.post("/api/auth/logout")
    _signup(client, "b@example.com")
    assert client.get("/api/pantry").json() == []
    assert client.patch(f"/api/pantry/{item['id']}", json={"quantity": 1}).status_code == 404
    assert client.delete(f"/api/pantry/{item['id']}").status_code == 404
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "a@example.com", "password": "password123"})
    assert client.delete(f"/api/pantry/{item['id']}").status_code == 204
    assert client.get("/api/pantry").json() == []
