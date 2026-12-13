from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models import Ingredient, IngredientAlias, Recipe, RecipeIngredient, RecipeStep, Substitution

INGREDIENT_DATA: list[tuple[str, str, tuple[str, ...]]] = [
    ("tomato", "vegetable", ("tomatoes",)),
    ("onion", "vegetable", ("onions",)),
    ("potato", "vegetable", ("potatoes",)),
    ("carrot", "vegetable", ("carrots",)),
    ("capsicum", "vegetable", ("bell pepper", "green pepper", "sweet pepper", "pepper")),  # "pepper" = bell pepper in the vision dataset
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
    # Classes the YOLO model can detect that weren't in the catalog yet
    ("apricot", "fruit", ("apricots",)),
    ("bean", "vegetable", ("beans", "green beans")),
    ("cherry", "fruit", ("cherries",)),
    ("courgette", "vegetable", ("zucchini",)),
    ("dragonfruit", "fruit", ("dragon fruit", "pitaya")),
    ("durian", "fruit", ()),
    ("fig", "fruit", ("figs",)),
    ("grape", "fruit", ("grapes",)),
    ("lychee", "fruit", ("litchi",)),
    ("peach", "fruit", ("peaches",)),
    ("pear", "fruit", ("pears",)),
    ("pineapple", "fruit", ()),
    ("plum", "fruit", ("plums",)),
    ("pomegranate", "fruit", ()),
    ("quince", "fruit", ()),
    ("radish", "vegetable", ("radishes", "mooli")),
    ("lettuce", "vegetable", ("salad", "salad greens")),
    ("strawberry", "fruit", ("strawberries",)),
    ("watermelon", "fruit", ()),
    # Masalas, spice blends and the spices Indian cooking leans on
    ("garam masala", "spice", ("garam masala powder",)),
    ("chole masala", "spice", ("chana masala", "channa masala", "chhole masala")),
    ("chaat masala", "spice", ()),
    ("sambar powder", "spice", ("sambar masala", "sambhar powder")),
    ("rasam powder", "spice", ("rasam masala",)),
    ("biryani masala", "spice", ("biriyani masala",)),
    ("pav bhaji masala", "spice", ()),
    ("tandoori masala", "spice", ("tandoori masala powder",)),
    ("kitchen king masala", "spice", ()),
    ("curry powder", "spice", ()),
    ("meat masala", "spice", ("chicken masala", "meat masala powder")),
    ("red chili powder", "spice", ("chili powder", "chilli powder", "red chilli powder", "lal mirch")),
    ("kashmiri chili powder", "spice", ("kashmiri red chilli powder", "kashmiri mirch")),
    ("coriander powder", "spice", ("dhania powder", "dhaniya powder", "ground coriander")),
    ("cumin powder", "spice", ("jeera powder", "ground cumin")),
    ("amchur", "spice", ("amchoor", "dry mango powder", "mango powder")),
    ("asafoetida", "spice", ("hing",)),
    ("kasuri methi", "herb", ("dried fenugreek leaves", "fenugreek leaves")),
    ("fenugreek seeds", "spice", ("methi seeds", "methi dana")),
    ("cardamom", "spice", ("elaichi", "green cardamom")),
    ("cloves", "spice", ("laung", "clove")),
    ("cinnamon", "spice", ("dalchini", "cinnamon stick")),
    ("bay leaf", "herb", ("tej patta", "bay leaves")),
    ("fennel seeds", "spice", ("saunf",)),
    ("nutmeg", "spice", ("jaiphal",)),
    ("black salt", "spice", ("kala namak",)),
    ("tamarind", "other", ("imli", "tamarind paste")),
    ("ghee", "dairy", ("clarified butter",)),
    ("butter", "dairy", ()),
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
    {
        "name": "Quick Chole with Chole Masala", "cuisine": "Indian", "meal_type": "main", "cooking_time": 35,
        "preparation_time": 15, "servings": 4, "difficulty": "medium", "dietary_tags": {"vegetarian": True, "vegan": True},
        "description": "A shortcut chole: chickpeas simmered in a tangy tomato and onion gravy using ready-made chole masala.",
        "items": [("chickpeas", 2, "cups cooked"), ("onion", 2, "pieces"), ("tomato", 2, "pieces"), ("ginger", 1, "tbsp"), ("garlic", 3, "cloves"), ("chole masala", 2, "tbsp"), ("turmeric", 0.5, "tsp"), ("cooking oil", None, None)],
        "steps": ["Warm oil and cook finely chopped onion until golden.", "Add ginger and garlic and cook for a minute.", "Add chopped tomato, turmeric and chole masala; cook until the oil separates.", "Stir in the chickpeas and a cup of water; simmer for 15 minutes, mashing a few chickpeas to thicken.", "Finish with salt and a squeeze of lemon, and serve with rice or bread."],
    },
    {
        "name": "Sambar", "cuisine": "Indian", "meal_type": "main", "cooking_time": 35,
        "preparation_time": 15, "servings": 4, "difficulty": "medium", "dietary_tags": {"vegetarian": True, "vegan": True},
        "description": "A South Indian lentil and vegetable stew flavoured with sambar powder and tamarind.",
        "items": [("lentils", 1, "cup"), ("tomato", 2, "pieces"), ("onion", 1, "piece"), ("carrot", 1, "piece"), ("sambar powder", 2, "tbsp"), ("tamarind", 1, "tbsp"), ("turmeric", 0.25, "tsp"), ("mustard seeds", 0.5, "tsp"), ("curry leaves", 8, "leaves"), ("cooking oil", None, None)],
        "steps": ["Cook the lentils with turmeric until completely soft, then mash lightly.", "Simmer chopped onion, carrot and tomato in water with the tamarind until tender.", "Add the lentils and sambar powder and simmer for 10 minutes.", "Heat oil, crackle the mustard seeds and curry leaves, and pour over the sambar.", "Taste for salt and serve with rice."],
    },
    {
        "name": "Egg Curry", "cuisine": "Indian", "meal_type": "main", "cooking_time": 25,
        "preparation_time": 10, "servings": 3, "difficulty": "easy", "dietary_tags": {"vegetarian": False, "contains_egg": True},
        "description": "Hard-boiled eggs in a spiced onion and tomato gravy.",
        "items": [("egg", 4, "pieces"), ("onion", 2, "pieces"), ("tomato", 2, "pieces"), ("ginger", 1, "tsp"), ("garlic", 2, "cloves"), ("garam masala", 1, "tsp"), ("red chili powder", 0.5, "tsp"), ("turmeric", 0.25, "tsp"), ("cooking oil", None, None)],
        "steps": ["Hard-boil the eggs, peel them and make a few shallow cuts.", "Cook chopped onion in oil until golden, then add ginger and garlic.", "Add tomato, turmeric and chili powder and cook down to a thick paste.", "Add a cup of water and simmer for 5 minutes, then add the eggs.", "Stir in the garam masala, simmer for 3 minutes and serve."],
    },
    {
        "name": "Chicken Curry", "cuisine": "Indian", "meal_type": "main", "cooking_time": 40,
        "preparation_time": 15, "servings": 4, "difficulty": "medium", "dietary_tags": {"vegetarian": False},
        "description": "Home-style chicken curry with onion, tomato and garam masala.",
        "items": [("chicken", 500, "g"), ("onion", 2, "pieces"), ("tomato", 2, "pieces"), ("ginger", 1, "tbsp"), ("garlic", 4, "cloves"), ("garam masala", 1.5, "tsp"), ("coriander powder", 1, "tbsp"), ("red chili powder", 1, "tsp"), ("turmeric", 0.5, "tsp"), ("cooking oil", None, None)],
        "steps": ["Brown chopped onion in oil, then add ginger and garlic.", "Add tomato and the turmeric, chili powder and coriander powder; cook until the oil separates.", "Add the chicken and stir to coat; cook for 5 minutes.", "Add a cup of water, cover and simmer for 20 minutes until the chicken is cooked through.", "Stir in the garam masala, rest for 5 minutes and serve."],
    },
    {
        "name": "Vegetable Biryani", "cuisine": "Indian", "meal_type": "main", "cooking_time": 40,
        "preparation_time": 20, "servings": 4, "difficulty": "medium", "dietary_tags": {"vegetarian": True, "vegan": True},
        "description": "Fragrant layered rice with vegetables and biryani masala.",
        "items": [("rice", 2, "cups"), ("carrot", 1, "piece"), ("green peas", 0.5, "cup"), ("onion", 2, "pieces"), ("tomato", 1, "piece"), ("biryani masala", 2, "tbsp"), ("ginger", 1, "tsp"), ("garlic", 3, "cloves"), ("bay leaf", 2, "leaves"), ("cooking oil", None, None)],
        "steps": ["Soak the rice for 20 minutes, then parboil it with the bay leaves until 70 percent cooked and drain.", "Fry sliced onion until deep golden and set half aside.", "Cook ginger, garlic, tomato, carrot and peas with the biryani masala until the vegetables soften.", "Layer the rice over the vegetables, top with the fried onion, cover tightly and steam on low heat for 20 minutes.", "Rest for 5 minutes, then fluff gently and serve."],
    },
    {
        "name": "Paneer Masala", "cuisine": "Indian", "meal_type": "main", "cooking_time": 25,
        "preparation_time": 10, "servings": 3, "difficulty": "easy", "dietary_tags": {"vegetarian": True},
        "description": "Paneer and capsicum in a thick tomato gravy with garam masala and kasuri methi.",
        "items": [("paneer", 250, "g"), ("capsicum", 1, "piece"), ("onion", 1, "piece"), ("tomato", 3, "pieces"), ("garlic", 2, "cloves"), ("garam masala", 1, "tsp"), ("kasuri methi", 1, "tsp"), ("red chili powder", 0.5, "tsp"), ("cooking oil", None, None)],
        "steps": ["Heat oil (or ghee, if you like) and cook chopped onion and garlic until soft.", "Add tomatoes and chili powder; cook until soft, cool slightly and blend smooth.", "Return the gravy to the pan, add capsicum and simmer for 5 minutes.", "Add paneer cubes, garam masala and crushed kasuri methi; simmer for 3 minutes.", "Serve hot with roti or rice."],
    },
]


# (ingredient, substitute, ratio of substitute per 1 of ingredient, culinary role, note)
# Drafted as sensible kitchen defaults, NOT reviewed by a chef or dietitian: is_verified stays False.
SUBSTITUTION_DATA: list[tuple[str, str, float | None, str, str]] = [
    ("lemon", "lime", 1.0, "acid", "Slightly more floral; works in dressings, marinades and curries."),
    ("lime", "lemon", 1.0, "acid", "A little less sharp; use the juice 1:1."),
    ("paneer", "tofu", 1.0, "protein", "Use firm tofu, pressed dry. Vegan; fry it first so it holds its shape."),
    ("tofu", "paneer", 1.0, "protein", "Richer and milder. Not vegan."),
    ("egg", "tofu", 0.25, "binder / scramble", "About 1/4 cup mashed firm tofu per egg for scrambles; not a good binder for baking."),
    ("chicken", "tofu", 1.0, "protein", "Firm tofu, pressed and cubed. Vegan; marinate well, it absorbs flavour."),
    ("chicken", "paneer", 1.0, "protein", "Good in curries and skewers; cooks faster."),
    ("chicken", "chickpeas", 1.0, "protein", "Best in stews and curries; add near the end."),
    ("cooking oil", "olive oil", 1.0, "fat", "Fine for most cooking; stronger flavour, lower smoke point for deep frying."),
    ("olive oil", "cooking oil", 1.0, "fat", "Neutral flavour; fine for cooking, less good for dressings."),
    ("milk", "coconut milk", 1.0, "liquid / richness", "Dairy-free and richer, with a coconut flavour. Use unsweetened."),
    ("coconut milk", "milk", 1.0, "liquid / richness", "Thinner and less rich; simmer a little longer to thicken."),
    ("onion", "spring onion", 1.0, "aromatic", "Milder; use the white and green parts, add later in cooking."),
    ("spring onion", "onion", 0.5, "aromatic", "Stronger; use about half and cook it longer."),
    ("green chili", "red chili", 1.0, "heat", "Similar heat; red is a little sweeter. Taste and adjust."),
    ("red chili", "green chili", 1.0, "heat", "Similar heat, more grassy. Taste and adjust."),
    ("thai chili", "green chili", 1.0, "heat", "Thai chilies are hotter: start with less."),
    ("green chili", "thai chili", 0.5, "heat", "Thai chilies are hotter: use about half."),
    ("basil", "thai basil", 1.0, "herb", "More anise-like; great in Asian dishes."),
    ("thai basil", "basil", 1.0, "herb", "Milder and sweeter."),
    ("cumin", "coriander seeds", 1.0, "spice", "Different, citrusy flavour; toast lightly first."),
    ("chickpeas", "black beans", 1.0, "legume", "Similar texture when cooked; smaller and softer."),
    ("black beans", "chickpeas", 1.0, "legume", "Firmer and nuttier."),
    ("lentils", "chickpeas", 1.0, "legume", "Chickpeas need longer cooking if dried; canned works as-is."),
    ("potato", "cauliflower", 1.0, "vegetable / starch", "Lower carb; cooks faster, so add it later."),
    ("potato", "carrot", 1.0, "vegetable / starch", "Sweeter; similar cooking time when diced."),
    ("rice", "quinoa", 1.0, "grain", "Cooks in about 15 minutes with a 1:2 grain-to-water ratio."),
    ("quinoa", "rice", 1.0, "grain", "Milder and softer; adjust the water."),
    ("soy sauce", "miso paste", 0.5, "salty / umami", "Dissolve in a little warm water; use less, it is thick and salty."),
    ("miso paste", "soy sauce", 2.0, "salty / umami", "Thinner and sharper; add gradually."),
    ("salt", "soy sauce", 2.0, "seasoning", "Adds colour and umami; reduce other salt."),
    ("brinjal", "courgette", 1.0, "vegetable", "Milder and softer; salt and drain to reduce water."),
    ("courgette", "brinjal", 1.0, "vegetable", "Meatier; salt and rest it first."),
    ("apple", "pear", 1.0, "fruit", "Softer and sweeter; good raw and baked."),
    ("pear", "apple", 1.0, "fruit", "Firmer and tarter."),
    ("peach", "plum", 1.0, "fruit", "Tarter; works raw and in baking."),
    ("spinach", "cabbage", 1.0, "leafy green", "Sturdier; shred it finely and cook a few minutes longer."),
    ("bean", "green peas", 1.0, "vegetable", "Sweeter and quicker to cook."),
    ("green peas", "bean", 1.0, "vegetable", "Cook a little longer."),
    # Masalas and spices
    ("garam masala", "curry powder", 1.0, "spice blend", "Milder and more turmeric-forward; add a pinch of black pepper."),
    ("garam masala", "chole masala", 1.0, "spice blend", "Tangier (contains amchur); reduce any lemon or tamarind in the dish."),
    ("garam masala", "meat masala", 1.0, "spice blend", "Savoury and a little hotter; taste before adding more chili."),
    ("chole masala", "garam masala", 1.0, "spice blend", "Add a pinch of amchur or a squeeze of lemon to get the tang."),
    ("biryani masala", "garam masala", 1.0, "spice blend", "Add a small pinch of chili powder and a few drops of lemon."),
    ("tandoori masala", "garam masala", 1.0, "spice blend", "Add red chili powder and a little kasuri methi for the tandoori character."),
    ("kitchen king masala", "garam masala", 1.0, "spice blend", "Less rounded; add a little coriander powder."),
    ("pav bhaji masala", "garam masala", 1.0, "spice blend", "Add a pinch of amchur and chili powder."),
    ("curry powder", "garam masala", 1.0, "spice blend", "Stronger and warmer; add a pinch of turmeric."),
    ("meat masala", "garam masala", 1.0, "spice blend", "Add some coriander powder and chili powder."),
    ("sambar powder", "rasam powder", 1.0, "spice blend", "Peppery and thinner in flavour; fine in a pinch."),
    ("rasam powder", "sambar powder", 1.0, "spice blend", "Milder and thicker; add a little black pepper."),
    ("cumin", "cumin powder", 0.75, "spice", "Use about 3/4 as much ground; add it later so it doesn't burn."),
    ("cumin powder", "cumin", 1.0, "spice", "Toast and grind first, or use whole at the start of cooking."),
    ("coriander seeds", "coriander powder", 0.75, "spice", "Use about 3/4 as much ground."),
    ("coriander powder", "coriander seeds", 1.0, "spice", "Crush or grind the seeds first."),
    ("red chili powder", "kashmiri chili powder", 1.5, "heat / colour", "Kashmiri is milder with a deeper red colour: use more."),
    ("kashmiri chili powder", "red chili powder", 0.67, "heat / colour", "Hotter and less red: use about two-thirds."),
    ("black pepper", "red chili powder", 0.5, "heat", "Different flavour, but similar heat: use about half."),
    ("red chili powder", "black pepper", 2.0, "heat", "Milder heat with a sharper bite."),
    ("amchur", "lemon", 1.0, "sourness", "Use lemon juice; add at the end so the flavour stays bright."),
    ("amchur", "lime", 1.0, "sourness", "Use lime juice; add at the end."),
    ("tamarind", "lemon", 1.0, "sourness", "Use lemon juice with a pinch of sugar or jaggery."),
    ("tamarind", "lime", 1.0, "sourness", "Use lime juice with a pinch of sugar or jaggery."),
    ("asafoetida", "garlic", None, "savoury aroma", "Use one small clove of garlic per pinch of hing. (Hing is often blended with wheat flour, so check the label if you avoid gluten.)"),
    ("cardamom", "cinnamon", 0.5, "warm spice", "Different but warming: use about half."),
    ("ghee", "butter", 1.0, "fat", "Melt it first; it browns and burns more easily than ghee."),
    ("ghee", "cooking oil", 0.8, "fat", "Loses the nutty flavour; use a little less."),
    ("butter", "ghee", 0.85, "fat", "Use slightly less; it has no water."),
    ("butter", "cooking oil", 0.8, "fat", "Loses richness; use a little less."),
]
_NOT_VEGAN = {"chicken", "egg", "milk", "paneer", "ghee", "butter"}
_HAS_DAIRY = {"milk", "paneer", "ghee", "butter"}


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


def seed_substitutions(db: Session) -> int:
    ingredients = {item.canonical_name: item for item in db.scalars(select(Ingredient)).all()}
    existing = {(row.ingredient_id, row.substitute_id) for row in db.scalars(select(Substitution)).all()}
    created = 0
    for original, substitute, ratio, role, note in SUBSTITUTION_DATA:
        a, b = ingredients.get(original), ingredients.get(substitute)
        if a is None or b is None or (a.id, b.id) in existing:
            continue
        db.add(Substitution(
            ingredient_id=a.id, substitute_id=b.id, substitution_ratio=ratio, culinary_role=role,
            compatibility_notes=note, is_verified=False,
            dietary_tags={"vegan": substitute not in _NOT_VEGAN, "dairy_free": substitute not in _HAS_DAIRY},
        ))
        created += 1
    return created


def apply_recipe_images(db) -> int:
    """Set image_url from app/data/recipe_images.json (built by scripts/fetch_recipe_images.py) where it is still empty."""
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "data" / "recipe_images.json"
    if not path.exists():
        return 0
    images = json.loads(path.read_text())
    updated = 0
    for recipe in db.query(Recipe).filter(Recipe.image_url.is_(None)).all():
        entry = images.get(recipe.name)
        if entry:
            recipe.image_url = entry["image_url"]
            updated += 1
    db.commit()
    return updated


def seed_database() -> tuple[int, int]:
    # Session.begin commits once on success and rolls back the entire seed on any error.
    with SessionLocal.begin() as db:
        ingredient_count = seed_ingredients(db)
        recipe_count = seed_recipes(db)
        db.flush()
        seed_substitutions(db)
        db.flush()
        apply_recipe_images(db)
        from app.database.translations import apply_translations
        apply_translations(db)
    return ingredient_count, recipe_count


if __name__ == "__main__":
    ingredients_added, recipes_added = seed_database()
    print(f"Seed complete: {ingredients_added} ingredients and {recipes_added} recipes added.")
