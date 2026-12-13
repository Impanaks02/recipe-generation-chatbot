from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient

from app.ai.providers.base import ProviderError
from app.api.chat import build_system_prompt, get_llm
from app.main import app


class FakeLLM:
    provider_name = "fake"
    model_name = "fake-1"

    def __init__(self, tokens: list[str], fail_after: bool = False) -> None:
        self.tokens, self.fail_after, self.calls = tokens, fail_after, []

    async def stream(self, system_prompt: str, turns) -> AsyncIterator[str]:
        self.calls.append((system_prompt, list(turns)))
        for token in self.tokens:
            yield token
        if self.fail_after:
            raise ProviderError("provider exploded", "provider_upstream", 502)


@pytest.fixture
def fake_llm(client: TestClient):
    llm = FakeLLM(["Try ", "a ", "frittata."])
    app.dependency_overrides[get_llm] = lambda: llm
    yield llm
    app.dependency_overrides.pop(get_llm, None)


def _signup(client: TestClient, email: str = "chef@example.com") -> None:
    r = client.post("/api/auth/signup", json={"name": "Chef", "email": email, "password": "password123"})
    assert r.status_code == 201


def _events(text: str) -> list[tuple[str, dict]]:
    out = []
    for block in text.strip().split("\n\n"):
        event, data = block.split("\n")
        out.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


def test_chat_requires_auth(client: TestClient) -> None:
    assert client.post("/api/chat/sessions", json={}).status_code == 401
    assert client.get("/api/chat/sessions").status_code == 401


def test_stream_and_persist_conversation(client: TestClient, fake_llm: FakeLLM) -> None:
    _signup(client)
    session = client.post("/api/chat/sessions", json={"context": {"ingredients": ["eggs"], "allergies": ["peanuts"]}}).json()
    r = client.post(f"/api/chat/sessions/{session['id']}/messages", json={"content": "What can I make with eggs?"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = _events(r.text)
    assert [e for e, _ in events] == ["token", "token", "token", "done"]
    assert "".join(d["text"] for e, d in events if e == "token") == "Try a frittata."

    detail = client.get(f"/api/chat/sessions/{session['id']}").json()
    assert [(m["role"], m["content"]) for m in detail["messages"]] == [
        ("user", "What can I make with eggs?"), ("assistant", "Try a frittata."),
    ]
    assert detail["title"] == "What can I make with eggs?"
    prompt = fake_llm.calls[0][0]
    assert "eggs" in prompt and "peanuts" in prompt

    r2 = client.post(f"/api/chat/sessions/{session['id']}/messages", json={"content": "make it spicier"})
    assert r2.status_code == 200
    roles = [role for role, _ in fake_llm.calls[1][1]]
    assert roles == ["user", "assistant", "user"]  # history is carried forward


def test_partial_reply_kept_and_error_event_on_failure(client: TestClient) -> None:
    llm = FakeLLM(["Half an ans"], fail_after=True)
    app.dependency_overrides[get_llm] = lambda: llm
    try:
        _signup(client)
        sid = client.post("/api/chat/sessions", json={}).json()["id"]
        events = _events(client.post(f"/api/chat/sessions/{sid}/messages", json={"content": "hi"}).text)
        assert [e for e, _ in events] == ["token", "error"]
        assert events[-1][1]["detail"] == "provider exploded"
        assert client.get(f"/api/chat/sessions/{sid}").json()["messages"][-1]["content"] == "Half an ans"
    finally:
        app.dependency_overrides.pop(get_llm, None)


def test_sessions_are_private_per_user(client: TestClient, fake_llm: FakeLLM) -> None:
    _signup(client, "a@example.com")
    sid = client.post("/api/chat/sessions", json={}).json()["id"]
    client.post("/api/auth/logout")
    _signup(client, "b@example.com")
    assert client.get(f"/api/chat/sessions/{sid}").status_code == 404
    assert client.post(f"/api/chat/sessions/{sid}/messages", json={"content": "hi"}).status_code == 404
    assert client.delete(f"/api/chat/sessions/{sid}").status_code == 404
    assert client.get("/api/chat/sessions").json() == []
    assert client.get(f"/api/chat/sessions/{uuid.uuid4()}").status_code == 404


def test_validation_and_delete(client: TestClient, fake_llm: FakeLLM) -> None:
    _signup(client)
    sid = client.post("/api/chat/sessions", json={}).json()["id"]
    assert client.post(f"/api/chat/sessions/{sid}/messages", json={"content": "   "}).status_code == 422
    assert client.post(f"/api/chat/sessions/{sid}/messages", json={"content": "x" * 4001}).status_code == 422
    assert client.delete(f"/api/chat/sessions/{sid}").status_code == 204
    assert client.get(f"/api/chat/sessions/{sid}").status_code == 404


def test_system_prompt_context() -> None:
    assert "ALLERGIES" not in build_system_prompt({})
    assert "ALLERGIES (never include): soy" in build_system_prompt({"allergies": ["soy"]})


def test_stalled_provider_times_out(client: TestClient, monkeypatch) -> None:
    import asyncio

    from app.core.config import settings

    class Stalled(FakeLLM):
        async def stream(self, system_prompt, turns):
            await asyncio.sleep(5)
            yield "never"

    monkeypatch.setattr(settings, "CHAT_REPLY_TIMEOUT_SECONDS", 0.1)
    app.dependency_overrides[get_llm] = lambda: Stalled([])
    try:
        _signup(client)
        sid = client.post("/api/chat/sessions", json={}).json()["id"]
        events = _events(client.post(f"/api/chat/sessions/{sid}/messages", json={"content": "hi"}).text)
        assert events == [("error", {"detail": "The assistant took too long to respond. Please try again."})]
    finally:
        app.dependency_overrides.pop(get_llm, None)


def test_chat_is_rate_limited_per_user(client: TestClient, fake_llm: FakeLLM, monkeypatch) -> None:
    from app.core import rate_limit
    from app.core.config import settings
    from redis.exceptions import RedisError

    def no_redis():
        raise RedisError("down")  # force the in-process fallback so the test is deterministic

    monkeypatch.setattr(rate_limit, "get_redis_client", no_redis)
    monkeypatch.setattr(settings, "CHAT_RATE_LIMIT_PER_MINUTE", 2)
    rate_limit._local_events.clear()
    _signup(client)
    sid = client.post("/api/chat/sessions", json={}).json()["id"]
    codes = [client.post(f"/api/chat/sessions/{sid}/messages", json={"content": "hi"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
