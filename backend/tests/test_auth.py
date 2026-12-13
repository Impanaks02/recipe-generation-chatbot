from __future__ import annotations

import io
import uuid

from fastapi.testclient import TestClient
from PIL import Image

SIGNUP = {"name": "Ada", "email": "Ada@Example.com", "password": "correct-horse"}


def _signup(client: TestClient, **overrides) -> dict:
    response = client.post("/api/auth/signup", json={**SIGNUP, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def _bearer(data: dict) -> dict:
    return {"Authorization": f"Bearer {data['access_token']}"}


def test_signup_login_me_flow(client: TestClient) -> None:
    data = _signup(client)
    assert data["user"]["email"] == "ada@example.com"
    assert "password" not in str(data)

    me = client.get("/api/auth/me", headers=_bearer(data))
    assert me.status_code == 200 and me.json()["name"] == "Ada"

    login = client.post("/api/auth/login", json={"email": "ADA@example.com", "password": "correct-horse"})
    assert login.status_code == 200
    assert login.json()["user"]["id"] == data["user"]["id"]


def test_duplicate_email_and_bad_credentials(client: TestClient) -> None:
    _signup(client)
    assert client.post("/api/auth/signup", json=SIGNUP).status_code == 409
    assert client.post("/api/auth/login", json={"email": "ada@example.com", "password": "wrong-pass"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "whatever1"}).status_code == 401


def test_signup_validation(client: TestClient) -> None:
    assert client.post("/api/auth/signup", json={**SIGNUP, "password": "short"}).status_code == 422
    assert client.post("/api/auth/signup", json={**SIGNUP, "email": "not-an-email"}).status_code == 422
    assert client.post("/api/auth/signup", json={**SIGNUP, "password": "x" * 100}).status_code == 422


def test_me_requires_valid_token(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_cookie_session_and_logout(client: TestClient) -> None:
    _signup(client)  # TestClient keeps the HttpOnly cookie
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), "red").save(buffer, "PNG")
    return buffer.getvalue()


def test_upload_attaches_signed_in_user_and_rejects_impersonation(client: TestClient) -> None:
    data = _signup(client)
    files = {"file": ("a.png", _png(), "image/png")}
    ok = client.post("/api/images/upload", files=files, headers=_bearer(data))
    assert ok.status_code == 201, ok.text

    other = str(uuid.uuid4())
    files = {"file": ("a.png", _png(), "image/png")}
    forged = client.post("/api/images/upload", files=files, data={"user_id": other}, headers=_bearer(data))
    assert forged.status_code == 403
