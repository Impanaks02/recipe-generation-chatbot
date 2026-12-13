"""Generate translations (hi, fr, kn, ta) for the ingredient catalog, built-in recipes and substitution notes
with the configured LLM, write them to app/data/translations/*.json and apply them to the database.

    python scripts/translate_content.py                  # everything that is missing
    python scripts/translate_content.py --only ingredients
    python scripts/translate_content.py --force          # redo existing entries

The output is machine-translated and NOT reviewed by native speakers; review the JSON before relying on it.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.ai.translation import script_problem, translate_texts  # noqa: E402
from app.core.i18n import TRANSLATED_LANGUAGES  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402
from app.database.translations import DATA_DIR, apply_translations  # noqa: E402
from app.models import Ingredient, Recipe, Substitution  # noqa: E402

CONCURRENCY = 1          # the free Gemini tier allows only ~15 requests/minute per model
MIN_INTERVAL = 5.0       # seconds between requests
_last_call = 0.0


def load(name: str) -> dict:
    path = DATA_DIR / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save(name: str, data: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / name).write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


async def translate_retry(texts: list[str], lang: str) -> list[str]:
    global _last_call
    for attempt in range(8):
        wait = MIN_INTERVAL - (asyncio.get_running_loop().time() - _last_call)
        if wait > 0:
            await asyncio.sleep(wait)
        _last_call = asyncio.get_running_loop().time()
        try:
            return await translate_texts(texts, lang)
        except Exception as exc:  # noqa: BLE001
            print(f"    retry {attempt + 1} ({lang}): {str(exc)[:80]}")
            await asyncio.sleep(20)
    raise RuntimeError(f"translation to {lang} kept failing")


async def ingredients(db, force: bool) -> None:
    data = load("ingredients.json")
    names = [n for n in db.scalars(select(Ingredient.canonical_name).order_by(Ingredient.canonical_name)).all()]
    for lang in TRANSLATED_LANGUAGES:
        todo = [n for n in names if force or lang not in data.get(n, {})]
        for start in range(0, len(todo), 60):
            chunk = todo[start:start + 60]
            for name, text in zip(chunk, await translate_retry(chunk, lang)):
                data.setdefault(name, {})[lang] = text
            save("ingredients.json", data)
        print(f"  ingredients -> {lang}: {len(todo)} translated")


async def recipes(db, force: bool) -> None:
    data = load("recipes.json")
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(recipe: Recipe, lang: str) -> None:
        if not force and lang in data.get(recipe.name, {}):
            return
        steps = [s.instruction for s in recipe.steps]
        async with sem:
            out = await translate_retry([recipe.name, recipe.description or "", *steps], lang)
        data.setdefault(recipe.name, {})[lang] = {"name": out[0], "description": out[1] if recipe.description else None, "steps": out[2:]}
        save("recipes.json", data)
        print(f"  recipe {recipe.name} -> {lang}")

    all_recipes = db.scalars(select(Recipe)).all()
    await asyncio.gather(*(one(r, lang) for r in all_recipes for lang in TRANSLATED_LANGUAGES))


async def substitutions(db, force: bool) -> None:
    data = load("substitutions.json")
    names = {i.id: i.canonical_name for i in db.scalars(select(Ingredient)).all()}
    rows = [(f"{names[s.ingredient_id]}|{names[s.substitute_id]}", s.compatibility_notes) for s in db.scalars(select(Substitution)).all() if s.compatibility_notes]
    for lang in TRANSLATED_LANGUAGES:
        todo = [(k, n) for k, n in rows if force or lang not in data.get(k, {})]
        for start in range(0, len(todo), 40):
            chunk = todo[start:start + 40]
            for (key, _), text in zip(chunk, await translate_retry([n for _, n in chunk], lang)):
                data.setdefault(key, {})[lang] = text
            save("substitutions.json", data)
        print(f"  substitution notes -> {lang}: {len(todo)} translated")


async def ui(force: bool) -> None:
    folder = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n"
    english = json.loads((folder / "en.json").read_text(encoding="utf-8"))
    keys = list(english)
    for lang in TRANSLATED_LANGUAGES:
        path = folder / f"{lang}.json"
        current = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        todo = [k for k in keys if force or k not in current]
        for start in range(0, len(todo), 50):
            chunk = todo[start:start + 50]
            for key, text in zip(chunk, await translate_retry([english[k] for k in chunk], lang)):
                current[key] = text
            path.write_text(json.dumps({k: current[k] for k in keys if k in current}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"  ui -> {lang}: {len(todo)} translated")


def strip_flagged_content() -> int:
    """Remove ingredient/recipe/substitution translations in the wrong script so the normal run regenerates them."""
    removed = 0
    ing = load("ingredients.json")
    for name, langs in ing.items():
        for lang in [l for l, v in langs.items() if script_problem(l, name, v)]:
            del langs[lang]; removed += 1
    save("ingredients.json", ing)
    rec = load("recipes.json")
    for name, langs in rec.items():
        for lang in list(langs):
            t = langs[lang]
            texts = [(name, t.get("name") or ""), *[("x" * 10, v) for v in [t.get("description") or "", *t.get("steps", [])] if v]]
            if any(script_problem(lang, src, v) for src, v in texts):
                del langs[lang]; removed += 1
    save("recipes.json", rec)
    sub = load("substitutions.json")
    for key, langs in sub.items():
        for lang in [l for l, v in langs.items() if script_problem(l, "x" * 10, v)]:
            del langs[lang]; removed += 1
    save("substitutions.json", sub)
    return removed


ALLOWED_UNTRANSLATED = {"brand"}  # 'Pantry to plate' is the product name


async def repair_ui() -> None:
    """Re-translate UI entries that are in the wrong script or were left in English."""
    folder = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n"
    english = json.loads((folder / "en.json").read_text(encoding="utf-8"))
    for lang in TRANSLATED_LANGUAGES:
        path = folder / f"{lang}.json"
        current = json.loads(path.read_text(encoding="utf-8"))
        for round_number in range(3):
            bad = [k for k in english if k not in ALLOWED_UNTRANSLATED and (k not in current or script_problem(lang, english[k], current[k]))]
            if not bad:
                break
            print(f"  {lang}: repairing {len(bad)} entries (round {round_number + 1})")
            for start in range(0, len(bad), 15):
                chunk = bad[start:start + 15]
                try:
                    for key, text in zip(chunk, await translate_retry([english[k] for k in chunk], lang)):
                        current[key] = text
                except RuntimeError as exc:
                    print("   ", exc)
            path.write_text(json.dumps({k: current[k] for k in english if k in current}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        left = [k for k in english if k not in ALLOWED_UNTRANSLATED and script_problem(lang, english[k], current.get(k, ""))]
        print(f"  {lang}: {len(left)} entries still flagged {left[:8]}")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["ingredients", "recipes", "substitutions", "ui"])
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--repair-content", action="store_true", help="drop wrong-script ingredient/recipe/substitution translations and regenerate them")
    parser.add_argument("--repair-ui", action="store_true", help="re-translate UI strings in the wrong script or left in English")
    args = parser.parse_args()
    if args.repair_ui:
        await repair_ui()
        return
    if args.repair_content:
        print("removed flagged entries:", strip_flagged_content())
    with SessionLocal() as db:
        if args.only in (None, "ingredients"): await ingredients(db, args.force)
        if args.only in (None, "recipes"): await recipes(db, args.force)
        if args.only in (None, "substitutions"): await substitutions(db, args.force)
        if args.only in (None, "ui"): await ui(args.force)
        print("applied to database:", apply_translations(db))


if __name__ == "__main__":
    asyncio.run(main())
