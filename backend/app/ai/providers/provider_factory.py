from app.ai.providers.base import ProviderError, RecipeLLM
from app.core.config import settings


def get_recipe_provider() -> RecipeLLM:
    """Instantiate exactly one provider; no paid cross-provider fallback."""
    provider = settings.LLM_PROVIDER.strip().lower()
    if provider == "gemini":
        from app.ai.providers.gemini_provider import GeminiRecipeProvider
        return GeminiRecipeProvider()
    if provider == "openai":
        from app.ai.providers.openai_provider import OpenAIRecipeProvider
        return OpenAIRecipeProvider()
    raise ProviderError("LLM_PROVIDER must be either 'gemini' or 'openai'")
