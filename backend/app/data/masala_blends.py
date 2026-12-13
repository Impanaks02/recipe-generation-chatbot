"""Home-made versions of common masala blends, for when the packet isn't in the pantry.

Parts are in teaspoons of the ground/whole spice. These are typical home-cook proportions, drafted without
review by a chef: treat them as a starting point and adjust to taste. Every component must be a catalog
ingredient (enforced by tests).
"""
from __future__ import annotations

from typing import TypedDict


class Blend(TypedDict):
    makes: str
    method: str
    components: list[tuple[str, float]]  # (catalog ingredient, teaspoons)


DIY_BLENDS: dict[str, Blend] = {
    "garam masala": {
        "makes": "about 8 tsp",
        "method": "Dry-toast the whole spices until fragrant, cool, then grind finely. Store airtight.",
        "components": [("coriander seeds", 2), ("cumin", 2), ("black pepper", 1), ("cardamom", 1), ("cinnamon", 1), ("cloves", 0.5)],
    },
    "chole masala": {
        "makes": "about 7 tsp",
        "method": "Toast the whole spices, cool and grind, then mix in the amchur.",
        "components": [("coriander seeds", 2), ("cumin", 1), ("black pepper", 0.5), ("cardamom", 0.5), ("cinnamon", 0.5), ("cloves", 0.25), ("amchur", 1)],
    },
    "curry powder": {
        "makes": "about 6 tsp",
        "method": "Toast the whole spices, cool and grind, then stir in the turmeric and chili powder.",
        "components": [("coriander seeds", 2), ("cumin", 1), ("turmeric", 1), ("red chili powder", 0.5), ("black pepper", 0.5), ("fenugreek seeds", 0.25)],
    },
    "sambar powder": {
        "makes": "about 9 tsp",
        "method": "Dry-roast everything except the turmeric until fragrant, cool, grind, then add the turmeric.",
        "components": [("coriander seeds", 4), ("red chili", 2), ("fenugreek seeds", 0.5), ("mustard seeds", 0.5), ("lentils", 1), ("turmeric", 0.5)],
    },
    "chaat masala": {
        "makes": "about 6 tsp",
        "method": "Dry-toast the cumin, cool and grind, then mix with the other powders.",
        "components": [("cumin", 2), ("amchur", 2), ("black salt", 1), ("black pepper", 0.5), ("red chili powder", 0.5)],
    },
    "tandoori masala": {
        "makes": "about 6.5 tsp",
        "method": "Mix all the powders well. Use about 2 tsp per 250 g of marinade base (yogurt, paneer, chicken).",
        "components": [("garam masala", 2), ("red chili powder", 1), ("coriander powder", 1), ("cumin powder", 1), ("kasuri methi", 1), ("turmeric", 0.5)],
    },
}
