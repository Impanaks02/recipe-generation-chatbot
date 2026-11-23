from __future__ import annotations

import asyncio
import base64

from openai import AsyncOpenAI
from pydantic import ValidationError

from app.ai.vision.base import VisionProvider, VisionProviderError
from app.ai.vision.prompts import INGREDIENT_VISION_PROMPT
from app.core.config import settings
from app.schemas.image_schema import VisionAnalysis


class OpenAIVisionProvider(VisionProvider):
    provider_name = "openai"

    def __init__(self) -> None:
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY is not configured")
        self.model_name = settings.OPENAI_VISION_MODEL
        self.client = AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY,
            timeout=settings.VISION_REQUEST_TIMEOUT_SECONDS,
            max_retries=0,
        )

    async def analyze(self, image_bytes: bytes, mime_type: str) -> VisionAnalysis:
        data_url = f"data:{mime_type};base64,{base64.b64encode(image_bytes).decode('ascii')}"
        try:
            async def request() -> object:
                return await asyncio.wait_for(
                    self.client.responses.parse(
                        model=self.model_name,
                        input=[{
                            "role": "user",
                            "content": [
                                {"type": "input_text", "text": INGREDIENT_VISION_PROMPT},
                                {"type": "input_image", "image_url": data_url, "detail": "high"},
                            ],
                        }],
                        text_format=VisionAnalysis,
                    ),
                    timeout=settings.VISION_REQUEST_TIMEOUT_SECONDS,
                )

            response = await self.request_with_retry(request)
            parsed = response.output_parsed
            if parsed is None:
                raise VisionProviderError("OpenAI returned no structured output")
            return VisionAnalysis.model_validate(parsed)
        except (ValidationError, ValueError) as exc:
            raise VisionProviderError("OpenAI returned invalid structured output") from exc
        except VisionProviderError:
            raise
        except Exception as exc:
            raise VisionProviderError("OpenAI vision request failed") from exc
