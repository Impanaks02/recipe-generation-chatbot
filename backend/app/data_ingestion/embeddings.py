from __future__ import annotations

import hashlib
from functools import lru_cache
from typing import Protocol

from app.core.config import settings


class EmbeddingUnavailable(RuntimeError):
    pass


class Embedder(Protocol):
    model_name: str
    model_version: str

    def encode(self, texts: list[str]) -> list[list[float]]: ...


class SentenceTransformerEmbedder:
    def __init__(self) -> None:
        self.model_name = settings.RECIPE_EMBEDDING_MODEL
        self._model = None
        self._model_version = settings.RECIPE_EMBEDDING_REVISION

    @property
    def model_version(self) -> str:
        self._load()
        return self._model_version

    def _load(self) -> None:
        if self._model is not None:
            return
        try:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(
                self.model_name,
                revision=settings.RECIPE_EMBEDDING_REVISION,
                local_files_only=settings.RECIPE_EMBEDDING_LOCAL_ONLY,
            )
            if self._model.get_sentence_embedding_dimension() != 384:
                self._model = None
                raise EmbeddingUnavailable("Configured embedding model must produce 384 dimensions")
            first_module = self._model._first_module()
            auto_model = getattr(first_module, "auto_model", None)
            config = getattr(auto_model, "config", None)
            self._model_version = getattr(config, "_commit_hash", None) or settings.RECIPE_EMBEDDING_REVISION
        except EmbeddingUnavailable:
            raise
        except Exception as exc:
            raise EmbeddingUnavailable(
                "Recipe embedding model is unavailable; ingredient matching remains available"
            ) from exc

    def encode(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        self._load()
        try:
            result = self._model.encode(
                texts,
                batch_size=settings.RECIPE_EMBEDDING_BATCH_SIZE,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            return result.tolist()
        except Exception as exc:
            raise EmbeddingUnavailable("Recipe embedding generation failed") from exc


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    return SentenceTransformerEmbedder()


def recipe_embedding_text(recipe) -> str:
    ingredients = sorted({item.ingredient.canonical_name for item in recipe.ingredients if item.ingredient is not None})
    parts = [recipe.name, recipe.description or "", "Ingredients: " + ", ".join(ingredients)]
    parts.extend(part for part in (recipe.cuisine, recipe.meal_type) if part)
    return "\n".join(parts)


def text_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
