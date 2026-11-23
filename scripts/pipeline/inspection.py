from __future__ import annotations

import argparse
from pathlib import Path

from .common import DATASETS_ROOT, IMAGE_EXTENSIONS, ensure_layout, iter_images, write_json


def inspect_image(path: Path) -> dict:
    result = {"path": str(path), "status": "valid", "errors": [], "width": None, "height": None, "format": None,
              "bytes": path.stat().st_size if path.exists() else 0}
    if not path.exists():
        result["status"] = "missing"
        result["errors"].append("missing")
        return result
    if path.suffix.lower() not in IMAGE_EXTENSIONS:
        result["status"] = "unsupported"
        result["errors"].append("unsupported extension")
        return result
    try:
        from PIL import Image
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            result["width"], result["height"] = image.size
            result["format"] = image.format
        if result["width"] == 0 or result["height"] == 0:
            result["status"] = "corrupted"
            result["errors"].append("zero dimensions")
        elif result["width"] < 32 or result["height"] < 32:
            result["status"] = "suspicious"
            result["errors"].append("unusually small image")
        elif result["width"] * result["height"] > 40_000_000:
            result["status"] = "suspicious"
            result["errors"].append("unusually large image")
    except Exception as exc:
        result["status"] = "corrupted"
        result["errors"].append(f"{type(exc).__name__}: {exc}")
    return result


def inspect_tree(root: Path) -> dict:
    records = [inspect_image(path) for path in iter_images(root)]
    counts = {}
    for record in records:
        counts[record["status"]] = counts.get(record["status"], 0) + 1
    return {"root": str(root), "total": len(records), "counts": counts, "images": records}


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect downloaded image datasets")
    parser.add_argument("--directory", type=Path, default=DATASETS_ROOT)
    args = parser.parse_args()
    ensure_layout()
    report = inspect_tree(args.directory)
    write_json(DATASETS_ROOT / "metadata" / "image_inspection.json", report)
    print(f"Inspected {report['total']} images")


if __name__ == "__main__":
    main()
