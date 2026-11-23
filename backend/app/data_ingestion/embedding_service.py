from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
import sys
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.data_ingestion.embeddings import Embedder, EmbeddingUnavailable, get_embedder, recipe_embedding_text, text_hash
from app.models import Recipe, RecipeEmbedding, RecipeIngredient
from app.database.session import SessionLocal


def generate_recipe_embeddings(
    db: Session,
    recipe_ids: Sequence[UUID] | None = None,
    embedder: Embedder | None = None,
    batch_size: int | None = None,
) -> dict[str, int | str]:
    embedder = embedder or get_embedder()
    statement = select(Recipe).options(
        selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient)
    ).order_by(Recipe.name)
    if recipe_ids is not None:
        if not recipe_ids:
            return {"model": embedder.model_name, "processed": 0, "skipped": 0}
        statement = statement.where(Recipe.id.in_(recipe_ids))
    recipes = list(db.scalars(statement).all())
    size = batch_size or settings.RECIPE_EMBEDDING_BATCH_SIZE
    processed = skipped = 0
    for offset in range(0, len(recipes), size):
        batch = recipes[offset:offset + size]
        texts = [recipe_embedding_text(recipe) for recipe in batch]
        hashes = [text_hash(value) for value in texts]
        existing = {
            row.recipe_id: row
            for row in db.scalars(select(RecipeEmbedding).where(
                RecipeEmbedding.recipe_id.in_([recipe.id for recipe in batch]),
                RecipeEmbedding.embedding_model == embedder.model_name,
                RecipeEmbedding.embedding_version == embedder.model_version,
                RecipeEmbedding.content_hash.in_(hashes),
            )).all()
        } if hashes else {}
        pending_indexes = [index for index, recipe in enumerate(batch) if recipe.id not in existing]
        skipped += len(batch) - len(pending_indexes)
        if not pending_indexes:
            continue
        vectors = embedder.encode([texts[index] for index in pending_indexes])
        if len(vectors) != len(pending_indexes) or any(len(vector) != 384 for vector in vectors):
            raise EmbeddingUnavailable("Embedding provider returned a vector with the wrong dimensions")
        for index, vector in zip(pending_indexes, vectors):
            recipe = batch[index]
            row = db.scalar(select(RecipeEmbedding).where(
                RecipeEmbedding.recipe_id == recipe.id,
                RecipeEmbedding.embedding_model == embedder.model_name,
            ))
            if row is None:
                row = RecipeEmbedding(recipe_id=recipe.id, embedding=vector, embedding_model=embedder.model_name,
                                      embedding_version=embedder.model_version, content_hash=hashes[index])
                db.add(row)
            else:
                row.embedding = vector
                row.embedding_version = embedder.model_version
                row.content_hash = hashes[index]
            processed += 1
        db.flush()
    db.commit()
    return {"model": embedder.model_name, "processed": processed, "skipped": skipped}


def semantic_search(
    db: Session,
    query: str,
    limit: int = 20,
    embedder: Embedder | None = None,
    cuisine: str | None = None,
):
    embedder = embedder or get_embedder()
    vector = embedder.encode([query])[0]
    if len(vector) != 384:
        raise EmbeddingUnavailable("Embedding provider returned a vector with the wrong dimensions")
    distance = RecipeEmbedding.embedding.cosine_distance(vector)
    statement = (
        select(Recipe, distance.label("distance"))
        .join(RecipeEmbedding, RecipeEmbedding.recipe_id == Recipe.id)
        .where(RecipeEmbedding.embedding_model == embedder.model_name)
    )
    if cuisine and cuisine.strip() and cuisine.strip().casefold() not in {"any", "any cuisine"}:
        statement = statement.where(func.lower(func.trim(Recipe.cuisine)) == cuisine.strip().casefold())
    statement = statement.order_by(distance).limit(limit)
    rows = db.execute(statement).all()
    return [(recipe, max(0.0, min(1.0, 1.0 - float(dist)))) for recipe, dist in rows]


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate or refresh real 384-dimensional recipe embeddings in batches")
    parser.add_argument("--batch-size", type=int, default=settings.RECIPE_EMBEDDING_BATCH_SIZE)
    args = parser.parse_args()
    try:
        with SessionLocal() as db:
            report = generate_recipe_embeddings(db, batch_size=args.batch_size)
        print(json.dumps(report, indent=2))
    except EmbeddingUnavailable as exc:
        print(json.dumps({"error": str(exc), "synthetic_embeddings_created": False}, indent=2), file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
