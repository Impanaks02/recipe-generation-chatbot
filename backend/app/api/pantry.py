from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.database.dependencies import get_db
from app.models import User, UserIngredient
from app.schemas.pantry import PantryItem, PantryItemCreate, PantryItemUpdate
from app.services.ingredient_normalizer import IngredientNormalizer

router = APIRouter(tags=["pantry"])


def _to_item(row: UserIngredient) -> PantryItem:
    days = (row.expiry_date - date.today()).days if row.expiry_date else None
    return PantryItem(
        id=row.id, ingredient_id=row.ingredient_id, name=row.ingredient.canonical_name,
        category=row.ingredient.category, quantity=row.quantity, unit=row.unit,
        expiry_date=row.expiry_date, source=row.source, days_until_expiry=days,
    )


def _owned(db: Session, item_id: int, user: User) -> UserIngredient:
    row = db.scalar(
        select(UserIngredient).options(selectinload(UserIngredient.ingredient))
        .where(UserIngredient.id == item_id, UserIngredient.user_id == user.id)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Pantry item not found")
    return row


@router.get("", response_model=list[PantryItem])
def list_pantry(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[PantryItem]:
    rows = db.scalars(
        select(UserIngredient).options(selectinload(UserIngredient.ingredient)).where(UserIngredient.user_id == user.id)
    ).all()
    items = [_to_item(r) for r in rows]
    # Soonest-expiring first, then items without a date, alphabetically within each group.
    return sorted(items, key=lambda i: (i.expiry_date is None, i.expiry_date or date.max, i.name))


@router.post("", response_model=PantryItem)
def add_item(payload: PantryItemCreate, response: Response, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> PantryItem:
    match = IngredientNormalizer(db).normalize(payload.name)
    if match.unresolved or match.ingredient_id is None:
        raise HTTPException(status_code=422, detail=f"“{payload.name}” isn't in the ingredient catalog yet")
    row = db.scalar(
        select(UserIngredient).options(selectinload(UserIngredient.ingredient))
        .where(UserIngredient.user_id == user.id, UserIngredient.ingredient_id == match.ingredient_id)
    )
    if row is None:
        row = UserIngredient(user_id=user.id, ingredient_id=match.ingredient_id, source="manual")
        db.add(row)
        response.status_code = status.HTTP_201_CREATED
    # Adding something you already have updates it rather than creating a duplicate.
    row.quantity, row.unit, row.expiry_date = payload.quantity, payload.unit, payload.expiry_date
    db.commit()
    db.refresh(row)
    return _to_item(_owned(db, row.id, user))


@router.patch("/{item_id}", response_model=PantryItem)
def update_item(item_id: int, payload: PantryItemUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> PantryItem:
    row = _owned(db, item_id, user)
    for field in payload.model_fields_set:
        setattr(row, field, getattr(payload, field))
    db.commit()
    return _to_item(_owned(db, item_id, user))


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Response:
    db.delete(_owned(db, item_id, user))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
