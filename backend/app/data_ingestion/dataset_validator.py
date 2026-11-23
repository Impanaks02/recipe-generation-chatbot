from __future__ import annotations

from typing import Any

from app.data_ingestion.base import ValidationIssue, ValidationResult
from app.data_ingestion.recipe_parser import parse_recipe


def validate_records(rows: list[dict[str, Any]], source: str | None = None) -> ValidationResult:
    result = ValidationResult()
    for number, row in enumerate(rows, start=1):
        try:
            record = parse_recipe(row, default_source=source)
            problems = []
            if not record.name:
                problems.append("missing recipe name")
            if not record.ingredients:
                problems.append("missing ingredients")
            if not record.instructions:
                problems.append("missing instructions")
            if problems:
                result.issues.append(ValidationIssue(number, "; ".join(problems)))
            else:
                result.valid_records.append(record)
        except (TypeError, ValueError, OverflowError) as exc:
            result.issues.append(ValidationIssue(number, str(exc)))
    return result
