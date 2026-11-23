from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.detection import router as detection_router
from app.api.health import router as health_router
from app.api.ingestion_admin import router as ingestion_admin_router
from app.api.image_upload import router as image_upload_router
from app.api.ingredients import router as ingredients_router
from app.api.recipes import router as recipes_router
from app.core.config import settings
from app.core.redis import close_redis


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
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
app.include_router(image_upload_router, prefix="/api/images")
app.include_router(detection_router, prefix="/api/ingredients")
app.include_router(ingredients_router, prefix="/api/ingredients")
app.include_router(recipes_router, prefix="/api/recipes")
app.include_router(ingestion_admin_router, prefix="/api")


@app.get("/", tags=["root"])
def read_root() -> dict[str, str]:
    return {"message": "Visual Recipe Assistant API", "status": "running"}
