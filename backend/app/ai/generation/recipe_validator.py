from __future__ import annotations

import re

from sqlalchemy import select

from app.models import Ingredient
from app.schemas.generation import GenerationRequest, RecipeDraft
from app.services.ingredient_normalizer import IngredientNormalizer


class RecipeValidationError(ValueError):
    pass


PLANT_CATEGORIES = {"vegetable", "fruit", "herb", "spice", "oil"}
ANIMAL_WORDS = {"chicken", "beef", "pork", "lamb", "fish", "shrimp", "prawn", "meat", "bacon", "gelatin"}
DAIRY_WORDS = {"milk", "cheese", "paneer", "butter", "cream", "yogurt", "ghee", "whey"}
GLUTEN_WORDS = {"wheat", "flour", "semolina", "pasta", "bread", "soy sauce", "miso"}
GLUTEN_SAFE_GRAINS = {"rice", "quinoa", "corn", "cornmeal"}
KNOWN_PLANT_PROTEINS = {"tofu", "chickpeas", "black beans", "lentils", "peanuts"}
KNOWN_OTHER_PLANTS = {"garlic", "ginger", "soy sauce", "miso paste", "kombu", "water", "salt", "coconut milk", "tamarind"}
# Commonly cut with wheat flour, so "gluten-free" can't be verified from the name alone.
GLUTEN_UNCERTAIN = {"asafoetida"}


def _text_without_listed_names(text: str, listed: list[Ingredient]) -> str:
    """Prepare the method text for the "unlisted ingredient mentioned" check.

    Names of ingredients that ARE listed are blanked out, so "cumin powder" doesn't also count as a mention of
    the different ingredient "cumin". Garlic cloves are rewritten to "garlic" so they don't read as the spice.
    """
    text = re.sub(r"(?<!\w)(?:garlic\s+cloves?|cloves?\s+of\s+garlic|cloves?\s+garlic)(?!\w)", " garlic ", text)
    names = {item.canonical_name.casefold() for item in listed}
    for item in listed:
        names.update(alias.alias.casefold() for alias in item.aliases)
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(r"(?<!\w)" + re.escape(name) + r"(?!\w)", " ", text)
    return text


def validate_and_annotate(db, request: GenerationRequest, draft: RecipeDraft) -> tuple[RecipeDraft, list[dict[str, object]], dict[str, bool | None]]:
    if request.cuisine and (not draft.cuisine or draft.cuisine.casefold() != request.cuisine.casefold()):
        raise RecipeValidationError("Generated recipe did not meet the requested cuisine")
    if draft.servings != request.servings:
        raise RecipeValidationError("Generated recipe did not meet the requested serving count")
    if request.difficulty and draft.difficulty != request.difficulty:
        raise RecipeValidationError("Generated recipe did not meet the requested difficulty")
    if request.max_preparation_time is not None and draft.preparation_time > request.max_preparation_time:
        raise RecipeValidationError("Generated recipe exceeds the preparation time limit")
    if request.max_cooking_time is not None and draft.cooking_time > request.max_cooking_time:
        raise RecipeValidationError("Generated recipe exceeds the cooking time limit")

    normalizer = IngredientNormalizer(db)
    available = {item.ingredient_id for item in normalizer.normalize_many(request.ingredients) if item.ingredient_id is not None}
    allergies = {item.ingredient_id for item in normalizer.normalize_many(request.allergies) if item.ingredient_id is not None}
    excluded = {item.ingredient_id for item in normalizer.normalize_many(request.excluded_ingredients) if item.ingredient_id is not None}
    if request.allergies and len(allergies) != len(request.allergies):
        raise RecipeValidationError("An allergy could not be matched to the ingredient catalog; generation stopped for safety")
    if request.excluded_ingredients and len(excluded) != len(request.excluded_ingredients):
        raise RecipeValidationError("An excluded ingredient could not be matched to the ingredient catalog")
    catalog = {item.id: item for item in db.query(Ingredient).all()}
    annotated: list[dict[str, object]] = []
    listed_ids: set[int] = set()
    diet_values: dict[str, bool | None] = {tag: (None if tag in {"high_protein", "low_carb"} else True) for tag in request.dietary_preferences}
    for component in draft.ingredients:
        normalized = normalizer.normalize(component.name)
        if normalized.ingredient_id in allergies:
            raise RecipeValidationError(f"Generated recipe contains a declared allergen: {component.name}")
        if normalized.ingredient_id in excluded:
            raise RecipeValidationError(f"Generated recipe contains an excluded ingredient: {component.name}")
        item = catalog.get(normalized.ingredient_id) if normalized.ingredient_id is not None else None
        if item is not None:
            listed_ids.add(item.id)
        if request.allergies and item is None:
            raise RecipeValidationError("An ingredient could not be identified while checking declared allergies")
        status = "unknown" if item is None else "available" if item.id in available else "missing"
        annotated.append({"name": component.name, "normalized_name": normalized.canonical_name,
                          "ingredient_id": normalized.ingredient_id, "quantity": component.quantity,
                          "unit": component.unit, "status": status, "optional": component.optional})
        hard_diets = [tag for tag in request.dietary_preferences if tag not in {"high_protein", "low_carb"}]
        if hard_diets:
            if item is None:
                raise RecipeValidationError(f"Cannot verify dietary compatibility of ingredient: {component.name}")
            name, category = item.canonical_name.casefold(), item.category.casefold()
            for diet in hard_diets:
                compatible: bool | None
                if diet in {"vegan", "vegetarian"}:
                    if name in ANIMAL_WORDS or name == "egg" or (diet == "vegan" and (name in DAIRY_WORDS or category == "dairy")):
                        compatible = False
                    elif category in PLANT_CATEGORIES or (category == "grain" and name not in {"wheat", "semolina", "pasta"}) or name in KNOWN_PLANT_PROTEINS or name in KNOWN_OTHER_PLANTS:
                        compatible = True
                    elif (category == "dairy" or name in DAIRY_WORDS) and diet == "vegetarian":  # paneer is catalogued as "protein"
                        compatible = True
                    else:
                        compatible = None
                elif diet == "dairy_free":
                    compatible = False if name in DAIRY_WORDS or category == "dairy" else True if category in PLANT_CATEGORIES or name in KNOWN_PLANT_PROTEINS or (category == "grain" and name in GLUTEN_SAFE_GRAINS) or name in KNOWN_OTHER_PLANTS else None
                elif diet == "egg_free":
                    compatible = False if name in {"egg", "eggs", "mayonnaise"} else True if category in PLANT_CATEGORIES or category in {"grain", "dairy"} or name in DAIRY_WORDS or name in KNOWN_PLANT_PROTEINS or name in KNOWN_OTHER_PLANTS else None
                elif diet == "gluten_free":
                    compatible = False if name in GLUTEN_WORDS else None if name in GLUTEN_UNCERTAIN else True if category in PLANT_CATEGORIES or category == "dairy" or name in DAIRY_WORDS or name in KNOWN_PLANT_PROTEINS or name in KNOWN_OTHER_PLANTS or name in GLUTEN_SAFE_GRAINS else None
                else:
                    compatible = None
                if compatible is False:
                    raise RecipeValidationError(f"Generated recipe violates dietary restriction '{diet}'")
                if compatible is None:
                    raise RecipeValidationError(f"Cannot verify '{diet}' compatibility of ingredient: {component.name}")
    method_text = _text_without_listed_names(
        " ".join(step.description.casefold() for step in draft.instructions),
        [catalog[i] for i in listed_ids],
    )
    for item in catalog.values():
        if item.id in listed_ids:
            continue
        ingredient_name = item.canonical_name.casefold()
        # Cheap substring prefilter: only run the word-boundary regex when the name appears at all.
        if ingredient_name in method_text and re.search(r"(?<!\w)" + re.escape(ingredient_name) + r"(?!\w)", method_text):
            raise RecipeValidationError(f"Cooking instructions refer to an ingredient missing from the ingredient list: {item.canonical_name}")
    return draft, annotated, diet_values
