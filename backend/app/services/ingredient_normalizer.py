from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ingredient, IngredientAlias


@dataclass(frozen=True)
class NormalizedIngredient:
    original_name: str
    normalized_name: str
    canonical_name: str | None
    ingredient_id: int | None
    unresolved: bool


class IngredientNormalizer:
    """Normalize only by exact canonical or alias match; never use fuzzy semantic merges."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self._canonical: dict[str, tuple[int, str]] | None = None
        self._aliases: dict[str, tuple[int, str]] | None = None

    def _load_catalog(self) -> None:
        if self._canonical is not None and self._aliases is not None:
            return
        self._canonical = {
            name: (ingredient_id, name)
            for ingredient_id, name in self.db.execute(select(Ingredient.id, Ingredient.canonical_name)).all()
        }
        self._aliases = {
            alias: (ingredient_id, canonical_name)
            for alias, ingredient_id, canonical_name in self.db.execute(
                select(IngredientAlias.alias, IngredientAlias.ingredient_id, Ingredient.canonical_name)
                .join(Ingredient, Ingredient.id == IngredientAlias.ingredient_id)
            ).all()
        }

    @staticmethod
    def clean_name(name: str) -> str:
        punctuation_cleaned = re.sub(r"[^\w\s]", " ", name.strip().lower())
        return re.sub(r"\s+", " ", punctuation_cleaned).strip()

    @staticmethod
    def _lookup_forms(clean: str) -> list[str]:
        forms = [clean]
        irregular = {"tomatoes": "tomato", "potatoes": "potato", "chillies": "chilli", "chilies": "chili", "leaves": "leaf"}
        if clean in irregular:
            forms.append(irregular[clean])
        elif clean.endswith("chillies"):
            forms.append(clean[:-8] + "chilli")
        elif clean.endswith("chilies"):
            forms.append(clean[:-7] + "chili")
        elif clean.endswith("y") and len(clean) > 2:
            forms.extend([clean[:-1] + "ies", clean + "s"])
        elif clean.endswith("leaf"):
            forms.append(clean[:-4] + "leaves")
        elif clean.endswith("seed"):
            forms.append(clean + "s")
        elif clean.endswith(("ch", "sh", "x", "z")):
            forms.append(clean + "es")
        elif not clean.endswith("s"):
            forms.append(clean + "s")
        elif clean.endswith("ies") and len(clean) > 3:
            forms.append(clean[:-3] + "y")
        elif clean.endswith(("ches", "shes", "xes", "zes", "oes")) and len(clean) > 4:
            forms.append(clean[:-2])
        elif clean.endswith("s") and not clean.endswith("ss") and len(clean) > 2:
            forms.append(clean[:-1])
        return list(dict.fromkeys(forms))

    def normalize(self, name: str) -> NormalizedIngredient:
        clean = self.clean_name(name)
        if not clean:
            return NormalizedIngredient(name, clean, None, None, True)
        self._load_catalog()
        for form in self._lookup_forms(clean):
            match = self._canonical.get(form) or self._aliases.get(form)
            if match is not None:
                ingredient_id, canonical_name = match
                return NormalizedIngredient(name, clean, canonical_name, ingredient_id, False)
        return NormalizedIngredient(name, clean, None, None, True)

    def normalize_many(self, names: list[str]) -> list[NormalizedIngredient]:
        return [self.normalize(name) for name in names]
