from __future__ import annotations

import argparse

from .common import DATASETS_ROOT, METADATA_ROOT, write_json


NORMALIZATION = {
    "bell pepper": "capsicum",
    "green pepper": "capsicum",
    "cilantro": "coriander leaves",
    "coriander": "coriander leaves",
    "aubergine": "brinjal",
    "aubegine": "brinjal",  # misspelling in the Zenodo/Roboflow agriculture dataset
    "eggplant": "brinjal",
    "scallion": "spring onion",
    "green onion": "spring onion",
    "garbanzo beans": "chickpeas",
}


def normalize_class_name(name: str) -> str:
    cleaned = " ".join(name.strip().lower().replace("-", " ").replace("_", " ").split())
    return NORMALIZATION.get(cleaned, cleaned)


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the ingredient class normalization map")
    parser.add_argument("--source-mapping", action="append", default=[], help="Dataset=class CSV")
    args = parser.parse_args()
    entries = {}
    for original, normalized in NORMALIZATION.items():
        entries[original] = {
            "original": original,
            "normalized": normalized,
            "source_datasets": [],
        }
    write_json(METADATA_ROOT / "class_mapping.json", {"class_mapping": entries})
    print("Generated class mapping")


if __name__ == "__main__":
    main()
