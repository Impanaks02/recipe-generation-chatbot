from __future__ import annotations

from dataclasses import dataclass
import traceback
import re
from typing import Protocol
from logging import Logger

from pydantic import ValidationError

from app.core.config import settings
from app.schemas.generation import RecipeDraft


class ProviderError(RuntimeError):
    def __init__(self, message: str, category: str = "provider_unavailable", status_code: int = 503):
        super().__init__(message)
        self.category = category
        self.status_code = status_code


class GenerationOutputError(RuntimeError):
    def __init__(self, message: str, category: str):
        super().__init__(message)
        self.category = category
        self.status_code = 502


def validation_error_category(error: ValidationError) -> str:
    if getattr(error, "title", "") == "Schema":
        return "provider_request_schema"
    errors = error.errors()
    if any(item.get("type") == "json_invalid" for item in errors):
        return "malformed_json"
    return "recipe_schema_validation"


def classify_provider_exception(error: Exception) -> tuple[str, int, str]:
    name = type(error).__name__.lower()
    message = str(error).lower()
    status = (getattr(error, "status_code", None) or getattr(error, "status", None)
              or getattr(error, "code", None))
    try:
        status = int(status) if status is not None else None
    except (TypeError, ValueError):
        status = None
    if status is None:
        match = re.search(r"\b([1-5]\d{2})\b", str(error))
        status = int(match.group(1)) if match else None
    if "lengthfinishreason" in name or "max_tokens" in message or "maximum token" in message:
        return "response_truncated", 502, "The AI provider response was truncated. Try a shorter request."
    if "timeout" in name or isinstance(error, TimeoutError):
        return "provider_timeout", 504, "The AI provider timed out before completing the recipe. Please retry."
    if status in {401, 403} or "authentication" in name or "permissiondenied" in name:
        return "provider_authentication", 503, "The configured AI provider rejected its credentials or access. Check the provider key and permissions."
    if status == 429 and any(term in message for term in ("quota", "billing", "resource exhausted", "insufficient_quota")):
        return "provider_quota", 503, "The AI provider quota or billing limit was reached. Check the provider account."
    if status == 429 or "ratelimit" in name or "rate limit" in message:
        return "provider_rate_limit", 503, "The AI provider is rate limiting requests. Please retry shortly."
    if status == 404 or "notfound" in name or "model not found" in message:
        return "provider_model_configuration", 503, "The configured AI model is unavailable to this provider account. Check the model name and access."
    if "connection" in name or "network" in message or "connecterror" in name:
        return "provider_network", 503, "The backend could not connect to the AI provider. Please retry shortly."
    if status is not None and status >= 500:
        return "provider_upstream", 502, "The AI provider returned an upstream error. Please retry shortly."
    return "provider_request", 502, "The AI provider rejected the recipe request. Check provider request and model configuration."


def log_original_exception(logger: Logger, provider: str, category: str, error: BaseException) -> None:
    """Log exception detail and traceback, redacting any configured credentials first."""
    message = str(error)
    formatted_traceback = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    for secret in (settings.GEMINI_API_KEY, settings.OPENAI_API_KEY):
        if secret:
            message = message.replace(secret, "[REDACTED]")
            formatted_traceback = formatted_traceback.replace(secret, "[REDACTED]")
    logger.error(
        "AI generation failure provider=%s category=%s exception_type=%s message=%s traceback=%s",
        provider, category, type(error).__name__, message, formatted_traceback,
    )


@dataclass(frozen=True)
class ProviderResult:
    draft: RecipeDraft
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class RecipeLLM(Protocol):
    provider_name: str
    model_name: str

    async def generate(self, system_prompt: str, user_prompt: str, timeout_seconds: float | None = None) -> ProviderResult: ...


# Failures where another model on the same provider may well succeed.
FALLBACK_CATEGORIES = {
    "provider_timeout", "provider_rate_limit", "provider_upstream", "provider_network", "provider_model_configuration",
}


def gemini_model_chain() -> list[str]:
    """Primary Gemini model followed by the distinct fallback model, if one is configured."""
    chain = [settings.GEMINI_MODEL]
    fallback = settings.GEMINI_FALLBACK_MODEL.strip()
    if fallback and fallback not in chain:
        chain.append(fallback)
    return chain
