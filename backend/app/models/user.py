from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"), nullable=False)

    preference: Mapped[Optional[UserPreference]] = relationship(back_populates="user", cascade="all, delete-orphan", uselist=False)
    ingredients: Mapped[list[UserIngredient]] = relationship(back_populates="user", cascade="all, delete-orphan")
    detections: Mapped[list[IngredientDetection]] = relationship(back_populates="user", cascade="all, delete-orphan")
    chat_sessions: Mapped[list[ChatSession]] = relationship(back_populates="user", cascade="all, delete-orphan")
    favorites: Mapped[list[Favorite]] = relationship(back_populates="user", cascade="all, delete-orphan")
    uploaded_images: Mapped[list[UploadedImage]] = relationship(back_populates="user")


class UserPreference(TimestampMixin, Base):
    __tablename__ = "user_preferences"
    __table_args__ = (UniqueConstraint("user_id", name="uq_user_preferences_user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    dietary_preferences: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    allergies: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    preferred_cuisines: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    max_cooking_time: Mapped[Optional[int]] = mapped_column(Integer)
    skill_level: Mapped[Optional[str]] = mapped_column(String(40))
    preferred_servings: Mapped[Optional[int]] = mapped_column(Integer)
    equipment: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    user: Mapped[User] = relationship(back_populates="preference")


class UserIngredient(TimestampMixin, Base):
    __tablename__ = "user_ingredients"
    __table_args__ = (
        CheckConstraint("source IN ('manual', 'image_detection')", name="source_valid"),
        UniqueConstraint("user_id", "ingredient_id", name="uq_user_ingredients_user_id_ingredient_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id", ondelete="RESTRICT"), nullable=False, index=True)
    quantity: Mapped[Optional[float]]
    unit: Mapped[Optional[str]] = mapped_column(String(40))
    expiry_date: Mapped[Optional[date]]
    source: Mapped[str] = mapped_column(String(30), default="manual", server_default=text("'manual'"), nullable=False)
    user: Mapped[User] = relationship(back_populates="ingredients")
    ingredient: Mapped[Ingredient] = relationship(back_populates="user_ingredients")


class IngredientDetection(Base):
    __tablename__ = "ingredient_detections"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    image_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("uploaded_images.id", ondelete="SET NULL"), nullable=True, index=True)
    image_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    model_name: Mapped[Optional[str]] = mapped_column(String(160))
    detection_method: Mapped[str] = mapped_column(String(80), nullable=False)
    raw_detection_results: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    normalized_results: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    confidence_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    confirmed_results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False)
    requires_confirmation: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"), nullable=False)
    user: Mapped[Optional[User]] = relationship(back_populates="detections")
    image: Mapped[Optional[UploadedImage]] = relationship(back_populates="detections")
