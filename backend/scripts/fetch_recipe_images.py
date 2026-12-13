"""Resolve dish photos for the seeded recipes from Wikipedia and cache the URLs in app/data/recipe_images.json.

Only exact, hand-picked article titles are used, so a recipe never gets a photo of a different dish. Recipes
without a confident match are left out and the UI shows a placeholder instead.

    python scripts/fetch_recipe_images.py          # fetch, write the JSON, apply to the database
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

OUT = Path(__file__).resolve().parents[1] / "app" / "data" / "recipe_images.json"

# recipe name -> English Wikipedia article whose lead photo shows (essentially) that dish
ARTICLES: dict[str, str] = {
    "Aloo Gobi": "Aloo gobhi",
    "Chana Masala": "Chana masala",
    "Quick Chole with Chole Masala": "Chole bhature",
    "Chinese Vegetable Fried Rice": "Fried rice",
    "Italian Tomato Basil Pasta": "Pasta al pomodoro",
    "Japanese Kombu Miso Soup": "Miso soup",
    "Lemon Rice": "Chitranna",
    "Mexican Black Bean Tacos": "Taco",
    "Palak Paneer": "Palak paneer",
    "Paneer Bhurji": "Paneer bhurji",
    "Paneer Masala": "Kadai paneer",
    "Sambar": "Sambar (dish)",
    "Vegetable Biryani": "Biryani",
    "Vegetable Khichdi": "Khichdi",
    "Vegetable Pulao": "Pilaf",
    "Vegetable Upma": "Upma",
}


def fetch_summary(client: httpx.Client, title: str) -> dict | None:
    url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_"))
    for attempt in range(6):
        response = client.get(url)
        if response.status_code == 429:  # polite backoff
            time.sleep(4 * (attempt + 1))
            continue
        return response.json() if response.status_code == 200 else None
    return None


def main() -> None:
    existing = json.loads(OUT.read_text()) if OUT.exists() else {}
    client = httpx.Client(timeout=20, follow_redirects=True,
                          headers={"User-Agent": "RecipeAppDev/0.1 (local development; dish image lookup)"})
    for recipe, article in ARTICLES.items():
        time.sleep(1.5)
        summary = fetch_summary(client, article)
        image = (summary or {}).get("thumbnail", {}).get("source") if summary else None
        if not image:
            print(f"  no image  {recipe}  ({article})")
            continue
        page = summary["content_urls"]["desktop"]["page"]
        existing[recipe] = {"image_url": image, "credit": f"Photo via Wikipedia: {summary['title']}", "credit_url": page}
        print(f"  ok        {recipe}  <- {summary['title']}")
    OUT.write_text(json.dumps(existing, indent=2, sort_keys=True) + "\n")

    from app.database.seed import apply_recipe_images
    from app.database.session import SessionLocal

    with SessionLocal() as db:
        print("applied to", apply_recipe_images(db), "recipes")


if __name__ == "__main__":
    main()
