"""The Gemini providers fall back to a second model when the first is slow, overloaded or unreachable."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.ai.providers.base import ProviderError
from app.ai.providers.chat import GeminiChatLLM
from app.ai.providers.gemini_provider import GeminiRecipeProvider
from app.core.config import settings
from tests.test_recipe_generation import make_draft


@pytest.fixture(autouse=True)
def _models(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_MODEL", "primary")
    monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODEL", "fallback")
    monkeypatch.setattr(settings, "GEMINI_PRIMARY_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", 0)


class UpstreamError(Exception):
    status_code = 503


def _recipe_provider(behaviour):
    """behaviour: model name -> 'slow' | 'error' | 'ok'."""
    calls: list[str] = []

    async def generate_content(*, model, **_):
        calls.append(model)
        action = behaviour[model]
        if action == "slow":
            await asyncio.sleep(5)
        if action == "error":
            raise UpstreamError("503 high demand")
        return SimpleNamespace(text=make_draft().model_dump_json(), candidates=[], usage_metadata=None)

    provider = GeminiRecipeProvider.__new__(GeminiRecipeProvider)
    provider.model_name = "primary"
    provider.client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    return provider, calls


@pytest.mark.parametrize("primary", ["slow", "error"])
def test_recipe_generation_falls_back_when_primary_is_slow_or_down(primary):
    provider, calls = _recipe_provider({"primary": primary, "fallback": "ok"})
    result = asyncio.run(provider.generate("sys", "user", timeout_seconds=10))
    assert calls == ["primary", "fallback"]
    assert result.model == "fallback"


def test_recipe_generation_uses_only_the_primary_when_it_works():
    provider, calls = _recipe_provider({"primary": "ok", "fallback": "ok"})
    assert asyncio.run(provider.generate("sys", "user", timeout_seconds=10)).model == "primary"
    assert calls == ["primary"]


def test_recipe_generation_fails_when_both_models_fail():
    provider, calls = _recipe_provider({"primary": "error", "fallback": "error"})
    with pytest.raises(ProviderError):
        asyncio.run(provider.generate("sys", "user", timeout_seconds=10))
    assert calls == ["primary", "fallback"]


def test_empty_fallback_setting_disables_fallback(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODEL", "")
    provider, calls = _recipe_provider({"primary": "error", "fallback": "ok"})
    with pytest.raises(ProviderError):
        asyncio.run(provider.generate("sys", "user", timeout_seconds=10))
    assert calls == ["primary"]


def _chat_llm(behaviour):
    calls: list[str] = []

    async def generate_content_stream(*, model, **_):
        calls.append(model)
        action = behaviour[model]
        if action == "error":
            raise UpstreamError("503 high demand")

        async def chunks():
            if action == "slow":
                await asyncio.sleep(5)
            if action == "break_midway":
                yield SimpleNamespace(text="Hel")
                raise UpstreamError("503 dropped")
            for part in ("Hello", " there"):
                yield SimpleNamespace(text=part)

        return chunks()

    llm = GeminiChatLLM.__new__(GeminiChatLLM)
    llm.model_name = "primary"
    llm.client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content_stream=generate_content_stream)))
    return llm, calls


async def _collect(llm):
    return [piece async for piece in llm.stream("sys", [("user", "hi")])]


@pytest.mark.parametrize("primary", ["slow", "error"])
def test_chat_falls_back_before_any_text_is_sent(primary):
    llm, calls = _chat_llm({"primary": primary, "fallback": "ok"})
    assert "".join(asyncio.run(_collect(llm))) == "Hello there"
    assert calls == ["primary", "fallback"]


def test_chat_does_not_switch_models_after_text_was_streamed():
    llm, calls = _chat_llm({"primary": "break_midway", "fallback": "ok"})
    collected: list[str] = []

    async def run():
        async for piece in llm.stream("sys", [("user", "hi")]):
            collected.append(piece)

    with pytest.raises(ProviderError):
        asyncio.run(run())
    assert collected == ["Hel"]   # partial text kept, no mixed-model reply
    assert calls == ["primary"]
