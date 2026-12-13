import asyncio
import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.detection import router as detection_router
from app.api.health import router as health_router
from app.api.ingestion_admin import router as ingestion_admin_router
from app.api.image_upload import router as image_upload_router
from app.api.ingredients import router as ingredients_router
from app.api.pantry import router as pantry_router
from app.api.profile import favorites_router, preferences_router
from app.api.recipes import router as recipes_router
from app.core.config import settings
from app.core.redis import close_redis
from app.data_ingestion.embeddings import get_embedder


logger = logging.getLogger(__name__)


def _warm_embedder() -> None:
    try:
        get_embedder()._load()  # type: ignore[attr-defined]
        logger.info("Embedding model loaded")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Embedding model warm-up skipped: %s", exc)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Warm the embedding model in the background so the first request isn't slow.
    # Failure is non-fatal: ingredient matching works without embeddings.
    warmup = asyncio.create_task(asyncio.to_thread(_warm_embedder))
    yield
    warmup.cancel()
    await close_redis()


app = FastAPI(
    title=settings.APP_NAME,
    description="A foundation for turning ingredient photos into recipe ideas.",
    version="0.2.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api/auth")
app.include_router(preferences_router, prefix="/api/users")
app.include_router(pantry_router, prefix="/api/pantry")
app.include_router(favorites_router, prefix="/api/favorites")
app.include_router(chat_router, prefix="/api/chat")
app.include_router(image_upload_router, prefix="/api/images")
app.include_router(detection_router, prefix="/api/ingredients")
app.include_router(ingredients_router, prefix="/api/ingredients")
app.include_router(recipes_router, prefix="/api/recipes")
app.include_router(ingestion_admin_router, prefix="/api")


@app.get("/", tags=["root"])
def read_root() -> dict[str, str]:
    return {"message": "Visual Recipe Assistant API", "status": "running"}
