from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_returns_running_status() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message": "Visual Recipe Assistant API", "status": "running"}
