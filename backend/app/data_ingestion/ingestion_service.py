from __future__ import annotations

import argparse
import json
import re
import unicodedata
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.orm import Session

from app.data_ingestion.csv_loader import load_csv
from app.data_ingestion.dataset_validator import validate_records
from app.data_ingestion.embedding_service import generate_recipe_embeddings
from app.data_ingestion.embeddings import EmbeddingUnavailable
from app.data_ingestion.json_loader import load_json, load_jsonl
from app.database.session import SessionLocal
from app.models import DatasetIngestionRun, Recipe, RecipeEmbedding, RecipeIngredient, RecipeStep, UnmatchedRecipeIngredient
from app.services.ingredient_normalizer import IngredientNormalizer


def resolve_format(path: str, format_name: str = "auto") -> str:
    selected = format_name.lower()
    if selected == "auto":
        suffix = Path(path).suffix.lower()
        selected = {".csv": "csv", ".json": "json", ".jsonl": "jsonl", ".ndjson": "jsonl"}.get(suffix, "")
    if selected not in {"csv", "json", "jsonl", "ndjson"}:
        raise ValueError("Supported dataset formats are CSV, JSON, and JSONL")
    return "jsonl" if selected == "ndjson" else selected


def load_dataset(path: str, format_name: str = "auto") -> tuple[str, list[dict[str, Any]]]:
    selected = resolve_format(path, format_name)
    loaders = {"csv": load_csv, "json": load_json, "jsonl": load_jsonl}
    if selected not in loaders:
        raise ValueError("Supported dataset formats are CSV, JSON, and JSONL")
    return selected, loaders[selected](path)


def normalize_recipe_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name.casefold())
    ascii_name = "".join(character for character in decomposed if not unicodedata.combining(character))
    return re.sub(r"[^a-z0-9]+", " ", ascii_name).strip()


def _signature(record_or_recipe, normalizer: IngredientNormalizer) -> tuple[str, ...]:
    if isinstance(record_or_recipe, Recipe):
        values = [item.ingredient.canonical_name for item in record_or_recipe.ingredients if item.ingredient is not None]
        values.extend(item.parsed_name.casefold() for item in record_or_recipe.unmatched_ingredients if item.review_status == "pending")
        return tuple(sorted(set(values)))
    values = []
    for item in record_or_recipe.ingredients:
        normalized = normalizer.normalize(item.parsed_name)
        values.append(normalized.canonical_name or normalizer.clean_name(item.parsed_name))
    return tuple(sorted(set(values)))


def read_dataset_metadata(path: str, format_name: str = "auto") -> dict[str, Any]:
    normalized_format = resolve_format(path, format_name)
    metadata: dict[str, Any] = {}
    if normalized_format == "json":
        with open(path, "r", encoding="utf-8") as source:
            root = json.load(source)
        if isinstance(root, dict):
            candidate = root.get("metadata") if isinstance(root.get("metadata"), dict) else root
            for key in ("dataset_name", "source", "license", "dataset_license", "attribution", "dataset_note"):
                if candidate.get(key) is not None:
                    metadata[key] = candidate[key]
    sidecar = Path(path).with_suffix(Path(path).suffix + ".metadata.json")
    if sidecar.is_file():
        with sidecar.open("r", encoding="utf-8") as source:
            candidate = json.load(source)
        if isinstance(candidate, dict):
            metadata.update(candidate)
    return metadata


def import_records(
    path: str,
    format_name: str,
    batch_size: int = 200,
    session: Session | None = None,
    dataset_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    normalized_format, rows = load_dataset(path, format_name)
    source_name = (dataset_metadata or {}).get("source") or (dataset_metadata or {}).get("dataset_name") or f"Local dataset: {Path(path).name}"
    validation = validate_records(rows, source=str(source_name))
    issues = [{"record_number": issue.record_number, "message": issue.message} for issue in validation.issues]
    imported = skipped = unmatched_count = 0
    imported_ids = []
    transaction = SessionLocal.begin() if session is None else nullcontext(session)
    with transaction as db:
        normalizer = IngredientNormalizer(db)
        existing = list(db.scalars(select(Recipe).options(
            selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient),
            selectinload(Recipe.unmatched_ingredients),
        )).all())
        existing_names = {recipe.id: normalize_recipe_name(recipe.name) for recipe in existing}
        existing_signatures = {recipe.id: _signature(recipe, normalizer) for recipe in existing}
        for index, record in enumerate(validation.valid_records, start=1):
            signature = _signature(record, normalizer)
            normalized_name = normalize_recipe_name(record.name)
            duplicate = False
            for recipe in existing:
                source_duplicate = bool(record.source_identifier and recipe.source_identifier == record.source_identifier and recipe.source == record.source)
                name_and_ingredients_duplicate = existing_names[recipe.id] == normalized_name and existing_signatures[recipe.id] == signature
                if source_duplicate or name_and_ingredients_duplicate:
                    duplicate = True
                    break
            if duplicate:
                skipped += 1
                continue

            recipe = Recipe(
                name=record.name,
                description=record.description,
                cuisine=record.cuisine,
                meal_type=record.meal_type,
                preparation_time=record.preparation_time,
                cooking_time=record.cooking_time,
                servings=record.servings,
                difficulty=record.difficulty,
                dietary_tags=record.dietary_tags,
                instructions_summary=record.description,
                image_url=record.image_url,
                source=record.source,
                source_url=record.source_url,
                source_identifier=record.source_identifier,
            )
            db.add(recipe)
            db.flush()
            for item in record.ingredients:
                normalized = normalizer.normalize(item.parsed_name)
                if normalized.ingredient_id is not None:
                    recipe.ingredients.append(RecipeIngredient(
                        ingredient_id=normalized.ingredient_id,
                        quantity=item.quantity,
                        unit=item.unit,
                        is_optional=item.is_optional,
                        preparation_note=item.preparation_note,
                        original_description=item.original_description,
                        parsed_name=item.parsed_name,
                    ))
                else:
                    recipe.unmatched_ingredients.append(UnmatchedRecipeIngredient(
                        original_description=item.original_description,
                        parsed_name=item.parsed_name or "unparsed ingredient",
                        quantity=item.quantity,
                        unit=item.unit,
                        preparation_note=item.preparation_note,
                        is_optional=item.is_optional,
                    ))
                    unmatched_count += 1
            recipe.steps.extend(RecipeStep(step_number=step, instruction=text) for step, text in enumerate(record.instructions, start=1))
            existing.append(recipe)
            existing_names[recipe.id] = normalized_name
            existing_signatures[recipe.id] = signature
            imported_ids.append(recipe.id)
            imported += 1
            if index % max(batch_size, 1) == 0:
                db.flush()
        run = DatasetIngestionRun(
            source_file=Path(path).name,
            dataset_format=normalized_format,
            status="completed" if not issues else "partial",
            records_seen=len(rows), imported=imported, skipped_duplicates=skipped,
            invalid=len(issues), unmatched_ingredients=unmatched_count,
            report={"issues": issues[:500], "issue_count": len(issues), "dataset_metadata": dataset_metadata or {}},
            finished_at=datetime.now(timezone.utc),
        )
        db.add(run)
        db.flush()
        run_id = run.id

    return {
        "run_id": str(run_id),
        "format": normalized_format,
        "records_seen": len(rows),
        "valid": len(validation.valid_records),
        "imported": imported,
        "skipped_duplicates": skipped,
        "invalid": len(issues),
        "unmatched_ingredients": unmatched_count,
        "issues": issues,
        "dataset_metadata": dataset_metadata or {},
        "imported_recipe_ids": imported_ids,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Preview, validate, and import local recipe CSV/JSON/JSONL datasets")
    parser.add_argument("--file", required=True, help="Path to a local dataset file")
    parser.add_argument("--format", choices=["auto", "csv", "json", "jsonl"], default="auto")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--preview", type=int, metavar="N", help="Print the first N raw records")
    action.add_argument("--validate", action="store_true", help="Validate the complete dataset without importing")
    action.add_argument("--import", dest="do_import", action="store_true", help="Import valid records in one transaction")
    parser.add_argument("--batch-size", type=int, default=200)
    parser.add_argument("--skip-embeddings", action="store_true", help="Import records without generating embeddings")
    parser.add_argument("--dataset-source", help="Dataset name or source to retain with the import run")
    parser.add_argument("--dataset-license", help="License identifier/text supplied with the dataset")
    parser.add_argument("--dataset-attribution", help="Attribution required by the dataset source")
    args = parser.parse_args()
    format_name, rows = load_dataset(args.file, args.format)
    if args.preview is not None:
        print(json.dumps(rows[:max(0, args.preview)], indent=2, ensure_ascii=False, default=str))
        return
    validation = validate_records(rows, source=f"Local dataset: {Path(args.file).name}")
    if args.validate:
        print(json.dumps({"format": format_name, "records_seen": len(rows), "valid": len(validation.valid_records),
                          "invalid": [{"record_number": item.record_number, "message": item.message} for item in validation.issues]}, indent=2))
        return
    metadata = read_dataset_metadata(args.file, format_name)
    for key, value in (("source", args.dataset_source), ("license", args.dataset_license), ("attribution", args.dataset_attribution)):
        if value:
            metadata[key] = value
    report = import_records(args.file, format_name, args.batch_size, dataset_metadata=metadata)
    imported_recipe_ids = report.pop("imported_recipe_ids", [])
    if report["imported"] and not args.skip_embeddings:
        try:
            with SessionLocal() as db:
                embedding_report = generate_recipe_embeddings(db, recipe_ids=imported_recipe_ids, embedder=None, batch_size=args.batch_size)
            report["embeddings"] = embedding_report
        except EmbeddingUnavailable as exc:
            report["embedding_warning"] = str(exc)
    print(json.dumps(report, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
