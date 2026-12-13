from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Protocol

from app.ai.providers.base import (
    FALLBACK_CATEGORIES, ProviderError, classify_provider_exception, gemini_model_chain, log_original_exception,
)
from app.core.config import settings

logger = logging.getLogger(__name__)

# (role, text) pairs where role is "user" or "assistant".
ChatTurn = tuple[str, str]


class ChatLLM(Protocol):
    provider_name: str
    model_name: str

    def stream(self, system_prompt: str, turns: list[ChatTurn]) -> AsyncIterator[str]: ...


class GeminiChatLLM:
    provider_name = "gemini"

    def __init__(self) -> None:
        if not settings.GEMINI_API_KEY:
            raise ProviderError("Gemini provider is selected but GEMINI_API_KEY is not configured")
        from google import genai

        self.model_name = settings.GEMINI_MODEL
        self.client = genai.Client(api_key=settings.GEMINI_API_KEY)

    async def stream(self, system_prompt: str, turns: list[ChatTurn]) -> AsyncIterator[str]:
        from google.genai import types

        contents = [
            types.Content(role="model" if role == "assistant" else "user", parts=[types.Part(text=text)])
            for role, text in turns
        ]
        loop = asyncio.get_running_loop()
        models = gemini_model_chain()
        for index, model in enumerate(models):
            is_last = index == len(models) - 1
            # The primary model must produce its first text within the budget, otherwise the fallback takes over.
            first_text_deadline = None if is_last else loop.time() + settings.GEMINI_PRIMARY_TIMEOUT_SECONDS
            emitted = False
            try:
                async def open_stream():
                    return await self.client.aio.models.generate_content_stream(
                        model=model,
                        contents=contents,
                        config=types.GenerateContentConfig(system_instruction=system_prompt, temperature=settings.LLM_TEMPERATURE),
                    )

                def remaining() -> float | None:
                    return None if emitted or first_text_deadline is None else max(first_text_deadline - loop.time(), 0.1)

                response = await asyncio.wait_for(open_stream(), timeout=remaining())
                chunks = response.__aiter__()
                while True:
                    try:
                        chunk = await asyncio.wait_for(chunks.__anext__(), timeout=remaining())
                    except StopAsyncIteration:
                        return
                    if chunk.text:
                        emitted = True
                        yield chunk.text
            except Exception as exc:
                category, status, message = classify_provider_exception(exc)
                log_original_exception(logger, self.provider_name, category, exc)
                if not emitted and not is_last and category in FALLBACK_CATEGORIES:
                    logger.warning("Gemini chat model %s failed (%s); falling back to %s", model, category, models[index + 1])
                    continue
                raise ProviderError(message, category, status) from exc


class OpenAIChatLLM:
    provider_name = "openai"

    def __init__(self) -> None:
        if not settings.OPENAI_API_KEY:
            raise ProviderError("OpenAI provider is selected but OPENAI_API_KEY is not configured")
        from openai import AsyncOpenAI

        self.model_name = settings.OPENAI_MODEL
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY, timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS, max_retries=0)

    async def stream(self, system_prompt: str, turns: list[ChatTurn]) -> AsyncIterator[str]:
        messages = [{"role": "system", "content": system_prompt}] + [{"role": r, "content": t} for r, t in turns]
        try:
            response = await self.client.chat.completions.create(
                model=self.model_name, messages=messages, stream=True, temperature=settings.LLM_TEMPERATURE
            )
            async for chunk in response:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as exc:
            category, status, message = classify_provider_exception(exc)
            log_original_exception(logger, self.provider_name, category, exc)
            raise ProviderError(message, category, status) from exc


def get_chat_llm() -> ChatLLM:
    provider = settings.LLM_PROVIDER.strip().lower()
    if provider == "gemini":
        return GeminiChatLLM()
    if provider == "openai":
        return OpenAIChatLLM()
    raise ProviderError("LLM_PROVIDER must be either 'gemini' or 'openai'")
