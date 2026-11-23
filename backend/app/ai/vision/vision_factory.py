from __future__ import annotations

from functools import lru_cache

from app.ai.vision.base import VisionProvider, VisionProviderUnavailable
from app.core.config import settings


@lru_cache(maxsize=1)
def get_vision_provider() -> VisionProvider:
    provider = settings.AI_PROVIDER.strip().lower()
    try:
        if provider == "gemini":
            from app.ai.vision.gemini_vision import GeminiVisionProvider

            return GeminiVisionProvider()
        if provider == "openai":
            from app.ai.vision.openai_vision import OpenAIVisionProvider

            return OpenAIVisionProvider()
    except (ImportError, ValueError) as exc:
        raise VisionProviderUnavailable(str(exc)) from exc
    raise VisionProviderUnavailable("Set AI_PROVIDER to 'gemini' or 'openai' and configure its API key")
