from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import seed
from app.models import Ingredient, Substitution


def _setup(db: Session) -> None:
    for name, cat in [("lemon", "fruit"), ("lime", "fruit"), ("paneer", "protein"), ("tofu", "protein"), ("chicken", "protein"), ("chickpeas", "protein")]:
        db.add(Ingredient(canonical_name=name, category=cat))
    db.flush()
    seed.seed_substitutions(db)
    db.commit()


def test_seed_is_idempotent_and_only_uses_catalog_ingredients(db_session: Session) -> None:
    _setup(db_session)
    first = db_session.query(Substitution).count()
    assert first > 0
    assert seed.seed_substitutions(db_session) == 0  # re-running adds nothing
    assert db_session.query(Substitution).count() == first
    assert all(not s.is_verified for s in db_session.query(Substitution))  # drafted data is never marked verified


def test_curated_data_is_internally_consistent() -> None:
    pairs = [(a, b) for a, b, *_ in seed.SUBSTITUTION_DATA]
    assert len(pairs) == len(set(pairs)), "duplicate substitution pair"
    assert all(a != b for a, b in pairs)
    catalog = {name for name, _, _ in seed.INGREDIENT_DATA}
    missing = {n for pair in pairs for n in pair} - catalog
    assert not missing, f"substitution data references ingredients missing from the catalog: {missing}"


def test_returns_options_for_missing_ingredient(client: TestClient, db_session: Session) -> None:
    _setup(db_session)
    data = client.get("/api/ingredients/substitutions", params={"names": "lemon"}).json()
    assert [o["name"] for o in data["substitutions"]["lemon"]] == ["lime"]
    assert data["substitutions"]["lemon"][0]["ratio"] == 1.0


def test_prefers_what_user_has_and_respects_exclusions(client: TestClient, db_session: Session) -> None:
    _setup(db_session)
    base = client.get("/api/ingredients/substitutions", params={"names": "chicken"}).json()["substitutions"]["chicken"]
    assert [o["name"] for o in base] == ["chickpeas", "paneer", "tofu"]  # alphabetical when nothing is owned
    have = client.get("/api/ingredients/substitutions", params={"names": "chicken", "have": "tofu"}).json()["substitutions"]["chicken"]
    assert have[0]["name"] == "tofu" and have[0]["available"] is True and have[1]["available"] is False
    excluded = client.get("/api/ingredients/substitutions", params={"names": "chicken", "exclude": "paneer, soy"}).json()["substitutions"]["chicken"]
    assert "paneer" not in [o["name"] for o in excluded]


def test_unknown_and_validation(client: TestClient, db_session: Session) -> None:
    _setup(db_session)
    data = client.get("/api/ingredients/substitutions", params={"names": "lemon, unobtainium"}).json()
    assert data["unresolved"] == ["unobtainium"] and "lemon" in data["substitutions"]
    assert client.get("/api/ingredients/substitutions").status_code == 422
    assert client.get("/api/ingredients/substitutions", params={"names": ""}).status_code == 422


def test_diy_blend_components_are_catalog_ingredients() -> None:
    from app.data.masala_blends import DIY_BLENDS

    catalog = {name for name, _, _ in seed.INGREDIENT_DATA}
    assert DIY_BLENDS, "expected at least one blend"
    for blend, spec in DIY_BLENDS.items():
        assert blend in catalog, f"{blend} is not a catalog ingredient"
        assert spec["components"] and all(name in catalog and tsp > 0 for name, tsp in spec["components"]), blend
        assert all(name != blend for name, _ in spec["components"])  # a blend can't contain itself


def test_masala_names_and_aliases_resolve_to_the_right_ingredient(db_session: Session) -> None:
    from app.services.ingredient_normalizer import IngredientNormalizer

    seed.seed_ingredients(db_session)
    db_session.flush()
    n = IngredientNormalizer(db_session)
    for text, canonical in [("Chana Masala", "chole masala"), ("hing", "asafoetida"), ("jeera powder", "cumin powder"),
                            ("Chilli powder", "red chili powder"), ("dhania powder", "coriander powder"), ("garam masalas", "garam masala"),
                            ("elaichi", "cardamom"), ("amchoor", "amchur"), ("sambar masala", "sambar powder")]:
        assert n.normalize(text).canonical_name == canonical, text


def test_api_returns_diy_blend_with_availability_and_honours_exclusions(client: TestClient, db_session: Session) -> None:
    seed.seed_ingredients(db_session)
    db_session.commit()
    data = client.get("/api/ingredients/substitutions", params={"names": "garam masala", "have": "cumin, black pepper"}).json()
    blend = data["diy_blends"]["garam masala"]
    assert {c["name"] for c in blend["components"] if c["available"]} == {"cumin", "black pepper"}
    assert blend["available_count"] == 2 and "grind" in blend["method"].lower()
    # a blend containing an excluded ingredient is never offered
    excluded = client.get("/api/ingredients/substitutions", params={"names": "garam masala", "exclude": "cloves"}).json()
    assert "garam masala" not in excluded["diy_blends"]
    assert client.get("/api/ingredients/substitutions", params={"names": "lemon"}).json()["diy_blends"] == {}
