from __future__ import annotations

import secrets
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.dependencies import get_db
from app.models import DatasetIngestionRun, Ingredient, Recipe, RecipeEmbedding, RecipeIngredient, UnmatchedRecipeIngredient
from app.schemas.recipe import (
    IngestionStatusResponse, UnmatchedIngredientAdminRead, UnmatchedIngredientCorrection,
)

router = APIRouter(prefix="/admin/ingestion", tags=["recipe dataset administration"])


def require_admin(x_admin_api_key: Optional[str] = Header(default=None)) -> None:
    configured = settings.ADMIN_API_KEY
    if not configured:
        raise HTTPException(status_code=503, detail="Ingestion administration is disabled until ADMIN_API_KEY is configured")
    if not x_admin_api_key or not secrets.compare_digest(x_admin_api_key, configured):
        raise HTTPException(status_code=403, detail="Administrative access denied")


@router.get("/status", response_model=IngestionStatusResponse, dependencies=[Depends(require_admin)])
def ingestion_status(db: Session = Depends(get_db)) -> IngestionStatusResponse:
    runs = list(db.scalars(select(DatasetIngestionRun).order_by(DatasetIngestionRun.started_at.desc()).limit(10)).all())
    return IngestionStatusResponse(
        recipe_count=db.scalar(select(func.count()).select_from(Recipe)) or 0,
        embedding_count=db.scalar(select(func.count()).select_from(RecipeEmbedding)) or 0,
        pending_unmatched_ingredients=db.scalar(select(func.count()).select_from(UnmatchedRecipeIngredient).where(UnmatchedRecipeIngredient.review_status == "pending")) or 0,
        recent_runs=[{
            "id": str(run.id), "source_file": run.source_file, "format": run.dataset_format,
            "status": run.status, "records_seen": run.records_seen, "imported": run.imported,
            "skipped_duplicates": run.skipped_duplicates, "invalid": run.invalid,
            "unmatched_ingredients": run.unmatched_ingredients,
            "dataset_metadata": run.report.get("dataset_metadata", {}),
            "started_at": run.started_at.isoformat(),
        } for run in runs],
    )


@router.get("/unmatched", response_model=list[UnmatchedIngredientAdminRead], dependencies=[Depends(require_admin)])
def list_unmatched(
    skip: int = Query(default=0, ge=0), limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[UnmatchedRecipeIngredient]:
    return list(db.scalars(
        select(UnmatchedRecipeIngredient).where(UnmatchedRecipeIngredient.review_status == "pending")
        .order_by(UnmatchedRecipeIngredient.id).offset(skip).limit(limit)
    ).all())


@router.post("/unmatched/{review_id}/correct", response_model=UnmatchedIngredientAdminRead, dependencies=[Depends(require_admin)])
def correct_unmatched(
    review_id: int,
    payload: UnmatchedIngredientCorrection,
    db: Session = Depends(get_db),
) -> UnmatchedRecipeIngredient:
    review = db.get(UnmatchedRecipeIngredient, review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="Unmatched ingredient not found")
    if review.review_status != "pending":
        raise HTTPException(status_code=409, detail="Unmatched ingredient was already resolved")
    ingredient = db.get(Ingredient, payload.ingredient_id)
    if ingredient is None:
        raise HTTPException(status_code=422, detail="Ingredient ID is not in the canonical ingredient catalog")
    try:
        existing = db.scalar(select(RecipeIngredient).where(
            RecipeIngredient.recipe_id == review.recipe_id,
            RecipeIngredient.ingredient_id == ingredient.id,
        ))
        if existing is None:
            db.add(RecipeIngredient(
                recipe_id=review.recipe_id,
                ingredient_id=ingredient.id,
                quantity=review.quantity,
                unit=review.unit,
                is_optional=review.is_optional,
                preparation_note=review.preparation_note,
                original_description=review.original_description,
                parsed_name=review.parsed_name,
            ))
        review.corrected_ingredient_id = ingredient.id
        review.review_status = "resolved"
        db.commit()
        db.refresh(review)
        return review
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=503, detail="Correction could not be saved") from exc
