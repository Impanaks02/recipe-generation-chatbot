from __future__ import annotations

import asyncio
import logging

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.ai.providers.base import (
    FALLBACK_CATEGORIES, gemini_model_chain,
    ProviderError, ProviderResult, classify_provider_exception,
    log_original_exception, validation_error_category,
)
from app.core.config import settings
from app.schemas.generation import RecipeDraft

logger = logging.getLogger(__name__)
# minItems/maxItems/minimum/maximum are deliberately NOT forwarded: Gemini rejects the recipe schema with
# "too many states for serving" when they are present. RecipeDraft still enforces every bound locally.
GEMINI_JSON_SCHEMA_KEYS = {
    "$id", "$defs", "$ref", "$anchor", "type", "format", "title", "description", "enum",
    "items", "prefixItems", "anyOf", "oneOf",
    "properties", "additionalProperties", "required", "propertyOrdering",
}


def _enum_name(value: object) -> str:
    return str(getattr(value, "name", None) or value or "").upper()


def _gemini_json_schema(node: object) -> object:
    """Project Pydantic JSON Schema onto Gemini's documented JSON Schema subset.

    Pydantic constraints remain enforced by RecipeDraft after the provider response;
    this projection only avoids sending unsupported schema keywords to Gemini.
    """
    if isinstance(node, dict):
        projected: dict[str, object] = {}
        for key, value in node.items():
            if key not in GEMINI_JSON_SCHEMA_KEYS:
                continue
            # Property names (and definition names) are user schema data, not
            # JSON Schema keywords. Preserve them while filtering each schema
            # value recursively.
            if key in {"properties", "$defs"} and isinstance(value, dict):
                projected[key] = {name: _gemini_json_schema(schema) for name, schema in value.items()}
            else:
                projected[key] = _gemini_json_schema(value)
        return projected
    if isinstance(node, list):
        return [_gemini_json_schema(value) for value in node]
    return node


class GeminiRecipeProvider:
    provider_name = "gemini"

    def __init__(self) -> None:
        if not settings.GEMINI_API_KEY:
            raise ProviderError("Gemini provider is selected but GEMINI_API_KEY is not configured")
        self.model_name = settings.GEMINI_MODEL
        self.client = genai.Client(api_key=settings.GEMINI_API_KEY)

    async def generate(self, system_prompt: str, user_prompt: str, timeout_seconds: float | None = None) -> ProviderResult:
        """Try the primary model with a short budget, then the fallback model with whatever time is left."""
        loop = asyncio.get_running_loop()
        total_deadline = loop.time() + (timeout_seconds or settings.LLM_REQUEST_TIMEOUT_SECONDS)
        models = gemini_model_chain()
        for index, model in enumerate(models):
            remaining = total_deadline - loop.time()
            is_last = index == len(models) - 1
            budget = remaining if is_last else min(remaining, settings.GEMINI_PRIMARY_TIMEOUT_SECONDS)
            try:
                return await self._generate_with(model, system_prompt, user_prompt, max(budget, 0.0))
            except ProviderError as exc:
                if is_last or exc.category not in FALLBACK_CATEGORIES:
                    raise
                logger.warning("Gemini model %s failed (%s); falling back to %s", model, exc.category, models[index + 1])
        raise ProviderError("The Gemini provider request failed.", "provider_unavailable", 503)

    async def _generate_with(self, model: str, system_prompt: str, user_prompt: str, timeout_budget: float) -> ProviderResult:
        deadline = asyncio.get_running_loop().time() + timeout_budget
        for attempt in range(settings.LLM_MAX_RETRIES + 1):
            try:
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    raise TimeoutError("LLM request deadline elapsed")
                response = await asyncio.wait_for(self.client.aio.models.generate_content(
                    model=model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        response_mime_type="application/json",
                        response_json_schema=_gemini_json_schema(RecipeDraft.model_json_schema()),
                        temperature=settings.LLM_TEMPERATURE,
                    ),
                ), timeout=remaining)
                candidates = getattr(response, "candidates", None) or []
                candidate = candidates[0] if candidates else None
                finish_reason = _enum_name(getattr(candidate, "finish_reason", None))
                if "MAX_TOKENS" in finish_reason:
                    error = ProviderError(
                        f"Gemini marked generation as truncated; finish_reason={finish_reason}",
                        "response_truncated", 502,
                    )
                    log_original_exception(logger, self.provider_name, error.category, error)
                    raise ProviderError("The AI provider response was truncated. Try a shorter request.", error.category, error.status_code)
                if not response.text:
                    block_reason = _enum_name(getattr(getattr(response, "prompt_feedback", None), "block_reason", None))
                    if block_reason and block_reason not in {"BLOCK_REASON_UNSPECIFIED", "0"}:
                        category, status, message = "provider_refusal", 502, "The AI provider could not complete this recipe request. Try adjusting the request."
                    else:
                        category, status, message = "empty_provider_response", 502, "The AI provider returned an empty recipe response. Please retry."
                    original = ProviderError(f"Gemini returned no text; finish_reason={finish_reason}; block_reason={block_reason}", category, status)
                    log_original_exception(logger, self.provider_name, category, original)
                    raise ProviderError(message, category, status)
                usage = getattr(response, "usage_metadata", None)
                return ProviderResult(
                    RecipeDraft.model_validate_json(response.text), self.provider_name, model,
                    getattr(usage, "prompt_token_count", None), getattr(usage, "candidates_token_count", None),
                )
            except ValidationError as exc:
                category = validation_error_category(exc)
                log_original_exception(logger, self.provider_name, category, exc)
                if category == "provider_request_schema":
                    raise ProviderError(
                        "Gemini rejected the configured structured-output schema before generation. Check Gemini JSON Schema compatibility.",
                        category, 502,
                    ) from exc
                raise
            except ProviderError:
                raise
            except Exception as exc:
                if attempt >= settings.LLM_MAX_RETRIES:
                    category, status, message = classify_provider_exception(exc)
                    log_original_exception(logger, self.provider_name, category, exc)
                    raise ProviderError(message, category, status) from exc
        raise ProviderError("The Gemini provider request failed.", "provider_unavailable", 503)
