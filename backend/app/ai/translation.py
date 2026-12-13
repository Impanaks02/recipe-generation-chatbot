"""LLM-backed translation of short texts (recipe names, steps, UI strings) into a supported language.

Recipes are always *generated and validated in English*; translation only changes how a validated result is shown.
"""
from __future__ import annotations

import asyncio
import json
import logging

from app.ai.providers.base import ProviderError, gemini_model_chain
from app.core.config import settings
from app.core.i18n import LANGUAGES, language_label

logger = logging.getLogger(__name__)

_INSTRUCTIONS = (
    "You are a professional translator for a cooking app. Translate each string in the JSON array into {language}. "
    "Rules: keep the array length and order exactly; keep numbers, units (g, ml, tsp, tbsp, min) and any {{placeholders}} "
    "or %s markers unchanged; use natural, everyday kitchen vocabulary; keep brand/app name 'Pantry to plate' as is; "
    "do not add explanations. Return only a JSON array of strings."
)


# Unicode blocks per script, used to reject translations that came back in the wrong language.
_SCRIPTS = {
    "devanagari": (0x0900, 0x097F), "kannada": (0x0C80, 0x0CFF), "tamil": (0x0B80, 0x0BFF), "telugu": (0x0C00, 0x0C7F),
    "bengali": (0x0980, 0x09FF), "gujarati": (0x0A80, 0x0AFF), "malayalam": (0x0D00, 0x0D7F), "gurmukhi": (0x0A00, 0x0A7F),
    "cyrillic": (0x0400, 0x04FF), "arabic": (0x0600, 0x06FF), "cjk": (0x4E00, 0x9FFF), "hangul": (0xAC00, 0xD7AF), "thai": (0x0E00, 0x0E7F),
}
_EXPECTED_SCRIPT = {"hi": "devanagari", "kn": "kannada", "ta": "tamil"}  # fr/en use the Latin alphabet


def scripts_in(text: str) -> set[str]:
    return {name for ch in text for name, (lo, hi) in _SCRIPTS.items() if lo <= ord(ch) <= hi}


def script_problem(language: str, source: str, translated: str) -> str | None:
    """Why ``translated`` is not an acceptable ``language`` translation of ``source``, or None if it looks fine."""
    expected = _EXPECTED_SCRIPT.get(language)
    found = scripts_in(translated)
    if found - ({expected} if expected else set()):
        return f"contains {', '.join(sorted(found - {expected}))} script"
    if expected and expected not in found and sum(c.isalpha() for c in source) >= 4:
        return f"not written in {expected} script"
    return None


async def _call_gemini(prompt: str, model: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    response = await asyncio.wait_for(client.aio.models.generate_content(
        model=model, contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1),
    ), timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS)
    return response.text or ""


async def _call_openai(prompt: str) -> str:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY, timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS, max_retries=0)
    response = await client.chat.completions.create(model=settings.OPENAI_MODEL, messages=[{"role": "user", "content": prompt}])
    return response.choices[0].message.content or ""


async def translate_texts(texts: list[str], language: str) -> list[str]:
    """Translate ``texts`` into ``language`` (a code from ``LANGUAGES``). Raises ProviderError on failure."""
    if not texts:
        return []
    if language not in LANGUAGES:
        raise ValueError(f"Unsupported language: {language}")
    prompt = _INSTRUCTIONS.format(language=language_label(language)) + "\n\n" + json.dumps(texts, ensure_ascii=False)
    last_error: Exception | None = None
    if settings.LLM_PROVIDER == "openai":
        models: list[str | None] = [None]
    else:
        if not settings.GEMINI_API_KEY:
            raise ProviderError("Translation needs a configured LLM provider key", "provider_authentication", 503)
        # Prefer the fast, stable model first; the primary model is the fallback.
        models = list(reversed(gemini_model_chain()))
    for model in models:
        try:
            raw = await (_call_openai(prompt) if model is None else _call_gemini(prompt, model))
            result = json.loads(raw)
            if isinstance(result, list) and len(result) == len(texts) and all(isinstance(item, str) for item in result):
                result = [item.strip() for item in result]
                # A wrong-script entry is never legitimate; a few untranslated brand/unit strings are tolerated.
                wrong = [(src, out) for src, out in zip(texts, result) if (p := script_problem(language, src, out)) and p.startswith("contains")]
                untranslated = [1 for src, out in zip(texts, result) if script_problem(language, src, out)]
                if not wrong and len(untranslated) <= max(1, len(texts) // 10):
                    return result
                last_error = ValueError(f"Translator output rejected: {len(wrong)} wrong-script, {len(untranslated)} untranslated")
            else:
                last_error = ValueError(f"Translator returned {type(result).__name__} of wrong shape")
        except Exception as exc:  # noqa: BLE001 - try the next model
            last_error = exc
            logger.warning("Translation with %s failed: %s", model or "openai", exc)
    raise ProviderError("The text could not be translated right now.", "translation_failed", 502) from last_error
