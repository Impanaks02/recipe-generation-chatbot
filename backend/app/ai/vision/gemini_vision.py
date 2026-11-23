from __future__ import annotations

import asyncio
from typing import Optional

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.ai.vision.base import VisionProvider, VisionProviderError
from app.ai.vision.prompts import INGREDIENT_VISION_PROMPT
from app.core.config import settings
from app.schemas.image_schema import VisionAnalysis


class GeminiVisionProvider(VisionProvider):
    provider_name = "gemini"

    def __init__(self) -> None:
        if not settings.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY is not configured")
        self.model_name = settings.GEMINI_VISION_MODEL
        self.client = genai.Client(api_key=settings.GEMINI_API_KEY)

    async def analyze(self, image_bytes: bytes, mime_type: str) -> VisionAnalysis:
        image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
        try:
            async def request() -> object:
                return await asyncio.wait_for(
                    self.client.aio.models.generate_content(
                        model=self.model_name,
                        contents=[INGREDIENT_VISION_PROMPT, image_part],
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            response_schema=VisionAnalysis,
                            temperature=0,
                        ),
                    ),
                    timeout=settings.VISION_REQUEST_TIMEOUT_SECONDS,
                )

            response = await self.request_with_retry(request)
            if not response.text:
                raise VisionProviderError("Gemini returned no structured output")
            return VisionAnalysis.model_validate_json(response.text)
        except (ValidationError, ValueError) as exc:
            raise VisionProviderError("Gemini returned invalid structured output") from exc
        except VisionProviderError:
            raise
        except Exception as exc:
            raise VisionProviderError("Gemini vision request failed") from exc
