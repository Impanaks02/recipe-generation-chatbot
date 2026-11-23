from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models import Ingredient, IngredientAlias, Recipe, RecipeIngredient, RecipeStep

INGREDIENT_DATA: list[tuple[str, str, tuple[str, ...]]] = [
    ("tomato", "vegetable", ("tomatoes",)),
    ("onion", "vegetable", ("onions",)),
    ("potato", "vegetable", ("potatoes",)),
    ("carrot", "vegetable", ("carrots",)),
    ("capsicum", "vegetable", ("bell pepper", "green pepper", "sweet pepper")),
    ("spinach", "vegetable", ("palak",)),
    ("cabbage", "vegetable", ()),
    ("cauliflower", "vegetable", ("gobi",)),
    ("cucumber", "vegetable", ()),
    ("brinjal", "vegetable", ("eggplant", "aubergine")),
    ("apple", "fruit", ()),
    ("banana", "fruit", ()),
    ("orange", "fruit", ()),
    ("mango", "fruit", ()),
    ("lemon", "fruit", ()),
    ("rice", "grain", ()),
    ("wheat", "grain", ()),
    ("oats", "grain", ()),
    ("quinoa", "grain", ()),
    ("paneer", "protein", ("cottage cheese",)),
    ("tofu", "protein", ()),
    ("egg", "protein", ("eggs",)),
    ("chicken", "protein", ()),
    ("chickpeas", "protein", ("chana", "garbanzo beans")),
    ("garlic", "other", ()),
    ("ginger", "other", ()),
    ("coriander leaves", "herb", ("cilantro",)),
    ("cumin", "spice", ("jeera",)),
    ("turmeric", "spice", ("haldi", "turmeric powder")),
    ("black pepper", "spice", ("peppercorn",)),
    ("olive oil", "oil", ()),
    ("cooking oil", "oil", ("vegetable oil", "neutral oil")),
    ("pasta", "grain", ()),
    ("soy sauce", "other", ()),
    ("black beans", "protein", ()),
    ("corn tortilla", "grain", ("corn tortillas", "tortilla")),
    ("lime", "fruit", ("limes",)),
    ("basil", "herb", ("basil leaves",)),
    ("thai basil", "herb", ("thai basil leaves",)),
    ("thai chili", "vegetable", ("thai chilies", "bird's eye chili")),
    ("miso paste", "other", ("miso",)),
    ("kombu", "other", ()),
    ("wakame", "vegetable", ()),
    ("water", "other", ()),
    ("salt", "spice", ()),
    ("coconut milk", "other", ()),
    ("green peas", "vegetable", ("peas",)),
    ("green chili", "vegetable", ("green chilli",)),
    ("spring onion", "vegetable", ("scallion", "green onion")),
    ("red chili", "vegetable", ("red chilli",)),
    ("coriander seeds", "spice", ()),
    ("lentils", "protein", ("dal",)),
    ("milk", "dairy", ()),
    ("peanuts", "protein", ("groundnuts",)),
    ("mustard seeds", "spice", ("rai",)),
    ("curry leaves", "herb", ()),
    ("semolina", "grain", ("sooji", "rava")),
]

RECIPES = [
    {
        "name": "Vegetable Pulao", "cuisine": "Indian", "meal_type": "main", "cooking_time": 30,
        "preparation_time": 15, "servings": 4, "difficulty": "easy", "dietary_tags": {"vegetarian": True},
        "description": "A one-pot rice dish with vegetables and warming spices.",
        "items": [("rice", 1.5, "cups"), ("carrot", 1, "piece"), ("green peas", 0.5, "cup"), ("onion", 1, "piece"), ("cumin", 1, "tsp"), ("cooking oil", None, None)],
        "steps": ["Rinse the rice until the water runs mostly clear.", "Warm oil in a pot and cook cumin and sliced onion until fragrant.", "Add diced carrot and peas; stir for a few minutes.", "Add rice and 3 cups water. Cover and simmer until the rice is tender.", "Rest covered for 5 minutes, then fluff and serve."],
    },
    {
        "name": "Tomato Rice", "cuisine": "Indian", "meal_type": "main", "cooking_time": 25,
        "preparation_time": 10, "servings": 3, "difficulty": "easy", "dietary_tags": {"vegetarian": True, "vegan": True},
        "description": "Rice cooked with a bright tomato, onion, and spice base.",
        "items": [("rice", 1.5, "cups"), ("tomato", 3, "pieces"), ("onion", 1, "piece"), ("garlic", 2, "cloves"), ("turmeric", 0.25, "tsp"), ("cooking oil", None, None)],
        "steps": ["Cook rice separately until just tender.", "Warm oil and cook chopped onion and garlic until soft.", "Add chopped tomatoes and turmeric; cook until tomatoes break down.", "Fold the cooked rice into the tomato mixture and warm through.", "Taste and serve hot."],
    },
    {
        "name": "Aloo Gobi", "cuisine": "Indian", "meal_type": "main", "cooking_time": 35,
        "preparation_time": 15, "servings": 4, "difficulty": "easy", "dietary_tags": {"vegetarian": True, "vegan": True},
        "description": "Potato and cauliflower cooked with ginger and turmeric.",
        "items": [("potato", 2, "pieces"), ("cauliflower", 1, "small head"), ("onion", 1, "piece"), ("ginger", 1, "tbsp"), ("turmeric", 0.5, "tsp"), ("cooking oil", None, None)],
        "steps": ["Cut the potato and cauliflower into bite-size pieces.", "Warm oil in a covered pan and soften the onion and ginger.", "Stir in turmeric, potato, cauliflower, and a splash of water.", "Cover and cook, stirring occasionally, until the vegetables are tender.", "Season to taste and serve."],
    },
    {
        "name": "Vegetable Upma", "cuisine": "Indian", "meal_type": "breakfast", "cooking_time": 20,
        "preparation_time": 10, "servings": 3, "difficulty": "easy", "dietary_tags": {"vegetarian": True},
        "description": "A savory semolina breakfast with vegetables and mustard seeds.",
        "items": [("semolina", 1, "cup"), ("carrot", 1, "piece"), ("green peas", 0.5, "cup"), ("onion", 1, "piece"), ("mustard seeds", 0.5, "tsp"), ("cooking oil", None, None)],
        "steps": ["Dry-toast semolina in a pan until lightly fragrant; set aside.", "Warm oil and pop the mustard seeds, then cook the onion until soft.", "Add diced carrot, peas, and 2.5 cups water; simmer until vegetables soften.", "Slowly stir in semolina, stirring to avoid lumps.", "Cover on low heat for 3 minutes and serve warm."],
    },
    {
        "name": "Palak Paneer", "cuisine": "Indian", "meal_type": "main", "cooking_time": 30,
        "preparation_time": 15, "servings": 4, "difficulty": "medium", "dietary_tags": {"vegetarian": True},
        "description": "Paneer in a gently spiced spinach sauce.",
        "items": [("spinach", 300, "g"), ("paneer", 200, "g"), ("onion", 1, "piece"), ("tomato", 1, "piece"), ("garlic", 2, "cloves"), ("ginger", 1, "tsp"), ("turmeric", 0.25, "tsp"), ("cooking oil", None, None)],
        "steps": ["Blanch spinach briefly, cool it, and blend into a coarse puree.", "Cook chopped onion, garlic, and ginger in a little oil until softened.", "Add chopped tomato and turmeric; cook until the tomato softens.", "Stir in spinach and simmer gently for 5 minutes.", "Add paneer cubes, warm through, and serve."],
    },
]


def seed_ingredients(db: Session) -> int:
    created = 0
    for name, category, aliases in INGREDIENT_DATA:
        ingredient = db.scalar(select(Ingredient).where(Ingredient.canonical_name == name))
        if ingredient is None:
            ingredient = Ingredient(canonical_name=name, category=category)
            db.add(ingredient)
            db.flush()
            created += 1
        for alias in aliases:
            exists = db.scalar(select(IngredientAlias.id).where(IngredientAlias.alias == alias))
            if exists is None:
                db.add(IngredientAlias(ingredient_id=ingredient.id, alias=alias))
    return created


def seed_recipes(db: Session) -> int:
    created = 0
    ingredients = {item.canonical_name: item for item in db.scalars(select(Ingredient)).all()}
    for data in RECIPES:
        if db.scalar(select(Recipe.id).where(Recipe.name == data["name"])) is not None:
            continue
        recipe = Recipe(
            name=data["name"], cuisine=data["cuisine"], meal_type=data["meal_type"],
            cooking_time=data["cooking_time"], preparation_time=data["preparation_time"],
            servings=data["servings"], difficulty=data["difficulty"], dietary_tags=data["dietary_tags"],
            description=data["description"], instructions_summary=data["description"], source="Phase 2 curated starter dataset",
        )
        for name, quantity, unit in data["items"]:
            recipe.ingredients.append(RecipeIngredient(ingredient=ingredients[name], quantity=quantity, unit=unit))
        for order, instruction in enumerate(data["steps"], start=1):
            recipe.steps.append(RecipeStep(step_number=order, instruction=instruction))
        db.add(recipe)
        created += 1
    return created


def seed_database() -> tuple[int, int]:
    # Session.begin commits once on success and rolls back the entire seed on any error.
    with SessionLocal.begin() as db:
        ingredient_count = seed_ingredients(db)
        recipe_count = seed_recipes(db)
    return ingredient_count, recipe_count


if __name__ == "__main__":
    ingredients_added, recipes_added = seed_database()
    print(f"Seed complete: {ingredients_added} ingredients and {recipes_added} recipes added.")
