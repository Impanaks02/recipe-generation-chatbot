from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class Recipe(TimestampMixin, Base):
    __tablename__ = "recipes"
    __table_args__ = (Index("ix_recipes_name", "name"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    cuisine: Mapped[Optional[str]] = mapped_column(String(80), index=True)
    meal_type: Mapped[Optional[str]] = mapped_column(String(80), index=True)
    cooking_time: Mapped[Optional[int]] = mapped_column(Integer)
    preparation_time: Mapped[Optional[int]] = mapped_column(Integer)
    difficulty: Mapped[Optional[str]] = mapped_column(String(40))
    servings: Mapped[Optional[int]] = mapped_column(Integer)
    dietary_tags: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    instructions_summary: Mapped[Optional[str]] = mapped_column(Text)
    image_url: Mapped[Optional[str]] = mapped_column(String(1024))
    source: Mapped[Optional[str]] = mapped_column(String(200))
    source_url: Mapped[Optional[str]] = mapped_column(String(1024))
    source_identifier: Mapped[Optional[str]] = mapped_column(String(200))
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    # {"hi": {"name": ..., "description": ..., "steps": [...]}}; English columns stay the source of truth.
    translations: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)

    ingredients: Mapped[list[RecipeIngredient]] = relationship(back_populates="recipe", cascade="all, delete-orphan", order_by="RecipeIngredient.id")
    steps: Mapped[list[RecipeStep]] = relationship(back_populates="recipe", cascade="all, delete-orphan", order_by="RecipeStep.step_number")
    embeddings: Mapped[list[RecipeEmbedding]] = relationship(back_populates="recipe", cascade="all, delete-orphan")
    favorites: Mapped[list[Favorite]] = relationship(back_populates="recipe", cascade="all, delete-orphan")
    unmatched_ingredients: Mapped[list[UnmatchedRecipeIngredient]] = relationship(back_populates="recipe", cascade="all, delete-orphan")


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"
    __table_args__ = (UniqueConstraint("recipe_id", "ingredient_id", name="uq_recipe_ingredients_recipe_id_ingredient_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id", ondelete="RESTRICT"), nullable=False, index=True)
    quantity: Mapped[Optional[float]] = mapped_column(Numeric(10, 3))
    unit: Mapped[Optional[str]] = mapped_column(String(40))
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    preparation_note: Mapped[Optional[str]] = mapped_column(String(240))
    original_description: Mapped[Optional[str]] = mapped_column(Text)
    parsed_name: Mapped[Optional[str]] = mapped_column(String(200))
    recipe: Mapped[Recipe] = relationship(back_populates="ingredients")
    ingredient: Mapped[Ingredient] = relationship(back_populates="recipe_ingredients")

    @property
    def ingredient_name(self) -> str:
        return self.ingredient.canonical_name


class RecipeStep(Base):
    __tablename__ = "recipe_steps"
    __table_args__ = (UniqueConstraint("recipe_id", "step_number", name="uq_recipe_steps_recipe_id_step_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True)
    step_number: Mapped[int] = mapped_column(Integer, nullable=False)
    instruction: Mapped[str] = mapped_column(Text, nullable=False)
    duration_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    recipe: Mapped[Recipe] = relationship(back_populates="steps")


class RecipeEmbedding(Base):
    __tablename__ = "recipe_embeddings"
    __table_args__ = (
        Index("ix_recipe_embeddings_embedding_hnsw", "embedding", postgresql_using="hnsw", postgresql_ops={"embedding": "vector_cosine_ops"}),
        UniqueConstraint("recipe_id", "embedding_model", name="uq_recipe_embeddings_recipe_id_embedding_model"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(384), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(120), nullable=False)
    embedding_version: Mapped[str] = mapped_column(String(80), nullable=False)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    recipe: Mapped[Recipe] = relationship(back_populates="embeddings")


class UnmatchedRecipeIngredient(Base):
    __tablename__ = "unmatched_recipe_ingredients"
    __table_args__ = (Index("ix_unmatched_recipe_ingredients_status", "review_status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True)
    original_description: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_name: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[Optional[float]] = mapped_column(Numeric(10, 3))
    unit: Mapped[Optional[str]] = mapped_column(String(40))
    preparation_note: Mapped[Optional[str]] = mapped_column(String(240))
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    review_status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending", nullable=False)
    corrected_ingredient_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ingredients.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    recipe: Mapped[Recipe] = relationship(back_populates="unmatched_ingredients")
    corrected_ingredient: Mapped[Optional[Ingredient]] = relationship()


class DatasetIngestionRun(Base):
    __tablename__ = "dataset_ingestion_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_file: Mapped[str] = mapped_column(String(1024), nullable=False)
    dataset_format: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    records_seen: Mapped[int] = mapped_column(Integer, nullable=False)
    imported: Mapped[int] = mapped_column(Integer, nullable=False)
    skipped_duplicates: Mapped[int] = mapped_column(Integer, nullable=False)
    invalid: Mapped[int] = mapped_column(Integer, nullable=False)
    unmatched_ingredients: Mapped[int] = mapped_column(Integer, nullable=False)
    report: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class GeneratedRecipe(Base):
    """AI output is stored separately from curated/imported recipes."""
    __tablename__ = "generated_recipes"

    __table_args__ = (Index("ix_generated_recipes_user_id_created_at", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # NULL for recipes generated while signed out; those stay readable by id only.
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    request_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    recipe_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    retrieved_recipe_ids: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    # Cached display translations of recipe_data per language; the validated English text is never replaced.
    translations: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
