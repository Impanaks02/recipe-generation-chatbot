"""Read-only smoke test for the configured ingredient normalizer and database.

Run from the backend directory with:
    .venv/bin/python test_ingredient_normalization.py
"""

from __future__ import annotations

import sys

from app.database.session import SessionLocal
from app.services.ingredient_normalizer import IngredientNormalizer


INPUTS = [
    "tomato",
    "tomatoes",
    "Tomato",
    "TOMATO",
    "onion",
    "onions",
    "potato",
    "potatoes",
    "capsicum",
    "bell pepper",
    "green pepper",
    "unknown ingredient xyzabc",
]


def main() -> int:
    try:
        with SessionLocal() as db:
            normalizer = IngredientNormalizer(db)
            results = [(name, normalizer.normalize(name)) for name in INPUTS]
    except Exception as exc:
        print(
            "Could not connect to the configured database or normalize ingredients.\n"
            "Check that PostgreSQL is running and backend/.env has a valid DATABASE_URL.\n"
            f"Error: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1

    print(
        f"{'Original input':<30} {'Normalized name':<30} "
        f"{'Canonical ingredient':<24} {'Canonical ID':<14} Lookup succeeded"
    )
    print("-" * 122)
    for original, result in results:
        succeeded = not result.unresolved and result.ingredient_id is not None
        print(
            f"{original:<30} {result.normalized_name:<30} "
            f"{(result.canonical_name or '—'):<24} "
            f"{(str(result.ingredient_id) if result.ingredient_id is not None else '—'):<14} "
            f"{succeeded}"
        )

    by_input = {original: result for original, result in results}
    failures: list[str] = []

    for canonical, variants in {
        "tomato": ["tomato", "tomatoes", "Tomato", "TOMATO"],
        "onion": ["onion", "onions"],
        "potato": ["potato", "potatoes"],
    }.items():
        ids = {by_input[name].ingredient_id for name in variants}
        if any(by_input[name].canonical_name != canonical for name in variants) or len(ids) != 1 or None in ids:
            failures.append(f"{canonical} variants did not resolve to one canonical ingredient ID")

    capsicum_names = ["capsicum", "bell pepper", "green pepper"]
    capsicum_results = [by_input[name] for name in capsicum_names]
    aliases_configured = all(
        result.canonical_name == "capsicum" and result.ingredient_id is not None
        for result in capsicum_results
    )
    if aliases_configured:
        if len({result.ingredient_id for result in capsicum_results}) != 1:
            failures.append("capsicum and its configured pepper aliases resolved to different IDs")
    else:
        missing = [name for name, result in zip(capsicum_names, capsicum_results) if result.unresolved]
        print("\nNote: these capsicum names are not all configured as aliases: " + ", ".join(missing))

    unknown = by_input["unknown ingredient xyzabc"]
    if not unknown.unresolved or unknown.ingredient_id is not None or unknown.canonical_name is not None:
        failures.append("unknown ingredient xyzabc unexpectedly matched a catalog ingredient")

    if failures:
        print("\nFAIL:")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print("\nPASS: normalization checks completed; no database records were changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
