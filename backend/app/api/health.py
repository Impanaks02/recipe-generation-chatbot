from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.redis import redis_health_check
from app.database.dependencies import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    database = "unavailable"
    pgvector = "unavailable"
    try:
        db.execute(text("SELECT 1"))
        database = "connected"
        extension = db.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar_one_or_none()
        pgvector = "available" if extension else "not_installed"
    except SQLAlchemyError:
        db.rollback()

    redis = "connected" if await redis_health_check() else "unavailable"
    status = "healthy" if database == "connected" and pgvector == "available" and redis == "connected" else "degraded"
    return {
        "status": status,
        "application": "Visual Recipe Assistant",
        "database": database,
        "pgvector": pgvector,
        "redis": redis,
    }
