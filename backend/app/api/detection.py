from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import get_optional_user, resolve_user_id
from app.database.dependencies import get_db
from app.models import Ingredient, IngredientDetection, User, UserIngredient
from app.schemas.image_schema import (
    ConfirmIngredientsRequest,
    ConfirmIngredientsResponse,
    ConfirmedIngredient,
    DetectionRecordResponse,
    DetectionRequest,
    DetectionResponse,
)
from app.services.detection_service import DetectionService, get_detection_record

router = APIRouter(tags=["ingredient detection"])


@router.post("/detect/vlm", response_model=DetectionResponse, status_code=201)
async def detect_vlm(
    payload: DetectionRequest,
    db: Session = Depends(get_db),
    current: Optional[User] = Depends(get_optional_user),
) -> DetectionResponse:
    return await DetectionService(db).detect_vlm(payload.image_id, resolve_user_id(current, payload.user_id))


@router.post("/detect/yolo", response_model=DetectionResponse, status_code=201)
async def detect_yolo(
    payload: DetectionRequest,
    db: Session = Depends(get_db),
    current: Optional[User] = Depends(get_optional_user),
) -> DetectionResponse:
    return await DetectionService(db).detect_yolo(payload.image_id, resolve_user_id(current, payload.user_id))


@router.post("/detect/hybrid", response_model=DetectionResponse, status_code=201)
async def detect_hybrid(
    payload: DetectionRequest,
    db: Session = Depends(get_db),
    current: Optional[User] = Depends(get_optional_user),
) -> DetectionResponse:
    return await DetectionService(db).detect_hybrid(payload.image_id, resolve_user_id(current, payload.user_id))


@router.get("/detections/{detection_id}", response_model=DetectionRecordResponse)
def read_detection(detection_id: UUID, db: Session = Depends(get_db)) -> DetectionRecordResponse:
    return get_detection_record(db, detection_id)


@router.post("/confirm", response_model=ConfirmIngredientsResponse)
def confirm_ingredients(
    payload: ConfirmIngredientsRequest,
    db: Session = Depends(get_db),
    current: Optional[User] = Depends(get_optional_user),
) -> ConfirmIngredientsResponse:
    payload.user_id = resolve_user_id(current, payload.user_id)
    record = db.scalar(select(IngredientDetection).where(IngredientDetection.id == payload.detection_id).with_for_update())
    if record is None:
        raise HTTPException(status_code=404, detail="Detection not found")

    user_id = payload.user_id or record.user_id
    if record.user_id is not None and payload.user_id is not None and record.user_id != payload.user_id:
        raise HTTPException(status_code=403, detail="Detection does not belong to this user")
    if user_id is not None and db.get(User, user_id) is None:
        raise HTTPException(status_code=404, detail="User not found")

    ingredient_ids = list(dict.fromkeys(payload.ingredient_ids))
    ingredients = list(db.scalars(select(Ingredient).where(Ingredient.id.in_(ingredient_ids))).all()) if ingredient_ids else []
    by_id = {ingredient.id: ingredient for ingredient in ingredients}
    missing_ids = [ingredient_id for ingredient_id in ingredient_ids if ingredient_id not in by_id]
    if missing_ids:
        raise HTTPException(status_code=422, detail={"message": "Unknown ingredient IDs", "ingredient_ids": missing_ids})

    confirmed = [
        {"ingredient_id": item.id, "canonical_name": item.canonical_name, "category": item.category, "confirmed_by_user": True}
        for item in ingredients
    ]
    try:
        record.confirmed_results = confirmed
        record.requires_confirmation = False
        if record.user_id is None and user_id is not None:
            record.user_id = user_id
        if user_id is not None:
            for item in ingredients:
                statement = pg_insert(UserIngredient).values(
                    user_id=user_id,
                    ingredient_id=item.id,
                    source="image_detection",
                ).on_conflict_do_update(
                    index_elements=[UserIngredient.user_id, UserIngredient.ingredient_id],
                    set_={"source": "image_detection"},
                )
                db.execute(statement)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Ingredient confirmation could not be saved") from exc

    return ConfirmIngredientsResponse(
        detection_id=record.id,
        confirmed_ingredients=[ConfirmedIngredient.model_validate(item) for item in confirmed],
        inventory_updated=user_id is not None,
        message=(
            "Confirmed ingredients were saved to inventory."
            if user_id is not None
            else "Confirmation was saved. Link a user account to add items to inventory."
        ),
    )
