from __future__ import annotations

import asyncio
import logging

from openai import AsyncOpenAI
from pydantic import ValidationError

from app.ai.providers.base import (
    ProviderError, ProviderResult, classify_provider_exception,
    log_original_exception, validation_error_category,
)
from app.core.config import settings
from app.schemas.generation import RecipeDraft

logger = logging.getLogger(__name__)


class OpenAIRecipeProvider:
    provider_name = "openai"

    def __init__(self) -> None:
        if not settings.OPENAI_API_KEY:
            raise ProviderError("OpenAI provider is selected but OPENAI_API_KEY is not configured")
        self.model_name = settings.OPENAI_MODEL
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY,
                                  timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS, max_retries=0)

    async def generate(self, system_prompt: str, user_prompt: str, timeout_seconds: float | None = None) -> ProviderResult:
        timeout_budget = timeout_seconds or settings.LLM_REQUEST_TIMEOUT_SECONDS
        deadline = asyncio.get_running_loop().time() + timeout_budget
        for attempt in range(settings.LLM_MAX_RETRIES + 1):
            try:
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    raise TimeoutError("LLM request deadline elapsed")
                response = await asyncio.wait_for(self.client.chat.completions.parse(
                    model=self.model_name,
                    messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
                    response_format=RecipeDraft,
                    temperature=settings.LLM_TEMPERATURE,
                ), timeout=remaining)
                draft = response.choices[0].message.parsed
                if draft is None:
                    finish_reason = str(response.choices[0].finish_reason or "").lower()
                    category = "response_truncated" if finish_reason == "length" else "empty_provider_response"
                    message = "The AI provider response was truncated. Try a shorter request." if category == "response_truncated" else "The AI provider returned no structured recipe. Please retry."
                    original = ProviderError(f"OpenAI returned no parsed recipe; finish_reason={finish_reason}", category, 502)
                    log_original_exception(logger, self.provider_name, category, original)
                    raise ProviderError(message, category, 502)
                usage = response.usage
                return ProviderResult(RecipeDraft.model_validate(draft), self.provider_name, self.model_name,
                                      usage.prompt_tokens if usage else None, usage.completion_tokens if usage else None)
            except ValidationError as exc:
                category = validation_error_category(exc)
                log_original_exception(logger, self.provider_name, category, exc)
                raise
            except ProviderError:
                raise
            except Exception as exc:
                if attempt >= settings.LLM_MAX_RETRIES:
                    category, status, message = classify_provider_exception(exc)
                    log_original_exception(logger, self.provider_name, category, exc)
                    raise ProviderError(message, category, status) from exc
        raise ProviderError("The OpenAI provider request failed.", "provider_unavailable", 503)
