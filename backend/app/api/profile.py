from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.dependencies import get_db
from app.models import Favorite, Recipe, User, UserPreference
from app.schemas.profile import PreferencesPayload
from app.schemas.recipe import RecipeSummary

preferences_router = APIRouter(tags=["profile"])
favorites_router = APIRouter(tags=["favorites"])


def _as_list(value: object) -> list[str]:
    return [str(v) for v in value] if isinstance(value, list) else []


def _to_payload(pref: UserPreference | None) -> PreferencesPayload:
    if pref is None:
        return PreferencesPayload()
    return PreferencesPayload(
        dietary_preferences=_as_list(pref.dietary_preferences),
        allergies=_as_list(pref.allergies),
        preferred_cuisines=_as_list(pref.preferred_cuisines),
        max_cooking_time=pref.max_cooking_time,
        skill_level=pref.skill_level,
        preferred_servings=pref.preferred_servings,
    )


@preferences_router.get("/me/preferences", response_model=PreferencesPayload)
def get_preferences(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> PreferencesPayload:
    return _to_payload(db.scalar(select(UserPreference).where(UserPreference.user_id == user.id)))


@preferences_router.put("/me/preferences", response_model=PreferencesPayload)
def save_preferences(payload: PreferencesPayload, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> PreferencesPayload:
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if pref is None:
        pref = UserPreference(user_id=user.id)
        db.add(pref)
    pref.dietary_preferences = payload.dietary_preferences
    pref.allergies = payload.allergies
    pref.preferred_cuisines = payload.preferred_cuisines
    pref.max_cooking_time = payload.max_cooking_time
    pref.skill_level = payload.skill_level
    pref.preferred_servings = payload.preferred_servings
    db.commit()
    return _to_payload(pref)


@favorites_router.get("", response_model=list[RecipeSummary])
def list_favorites(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[Recipe]:
    stmt = (
        select(Recipe)
        .join(Favorite, Favorite.recipe_id == Recipe.id)
        .where(Favorite.user_id == user.id)
        .order_by(Favorite.created_at.desc())
    )
    return list(db.scalars(stmt))


@favorites_router.get("/ids", response_model=list[UUID])
def favorite_ids(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[UUID]:
    return list(db.scalars(select(Favorite.recipe_id).where(Favorite.user_id == user.id)))


@favorites_router.put("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_favorite(recipe_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Response:
    if db.get(Recipe, recipe_id) is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    db.execute(pg_insert(Favorite).values(user_id=user.id, recipe_id=recipe_id).on_conflict_do_nothing(constraint="uq_favorites_user_id_recipe_id"))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@favorites_router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_favorite(recipe_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Response:
    favorite = db.scalar(select(Favorite).where(Favorite.user_id == user.id, Favorite.recipe_id == recipe_id))
    if favorite is not None:
        db.delete(favorite)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
