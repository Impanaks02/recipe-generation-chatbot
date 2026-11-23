from __future__ import annotations

from abc import ABC, abstractmethod
import asyncio
from collections.abc import Awaitable, Callable

from app.schemas.image_schema import VisionAnalysis


class VisionProviderError(RuntimeError):
    pass


class VisionProviderUnavailable(VisionProviderError):
    pass


class VisionProvider(ABC):
    provider_name: str
    model_name: str

    async def request_with_retry(self, request: Callable[[], Awaitable[object]]) -> object:
        """Retry one transient request once; malformed model output is not retried."""
        for attempt in range(2):
            try:
                return await request()
            except Exception as exc:
                status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                transient = (
                    isinstance(exc, (asyncio.TimeoutError, TimeoutError, ConnectionError, OSError))
                    or status == 429
                    or (isinstance(status, int) and status >= 500)
                    or "timeout" in type(exc).__name__.lower()
                    or "connection" in type(exc).__name__.lower()
                )
                if attempt == 0 and transient:
                    await asyncio.sleep(0.2)
                    continue
                raise
        raise AssertionError("retry loop exited unexpectedly")

    @abstractmethod
    async def analyze(self, image_bytes: bytes, mime_type: str) -> VisionAnalysis:
        raise NotImplementedError
