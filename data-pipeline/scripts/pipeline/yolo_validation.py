from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from .common import DATASETS_ROOT, ensure_layout, iter_images, write_json


def load_names(data_yaml: Path) -> list[str] | None:
    if not data_yaml.exists():
        return None
    try:
        data = yaml.safe_load(data_yaml.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        return None
    names = data.get("names") if isinstance(data, dict) else None
    if isinstance(names, dict):
        return [names[key] for key in sorted(names, key=lambda item: int(item) if str(item).isdigit() else item)]
    return names if isinstance(names, list) else None


def validate_annotation_file(annotation: Path, names: list[str] | None = None) -> list[str]:
    errors = []
    if not annotation.exists():
        return ["missing annotation"]
    try:
        lines = annotation.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError as exc:
        return [f"cannot read annotation: {exc}"]
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        values = line.split()
        if len(values) != 5:
            errors.append(f"line {line_number}: expected 5 values, got {len(values)}")
            continue
        try:
            class_id = int(values[0])
            x, y, width, height = map(float, values[1:])
        except ValueError:
            errors.append(f"line {line_number}: invalid numeric value")
            continue
        if names is not None and (class_id < 0 or class_id >= len(names)):
            errors.append(f"line {line_number}: class ID {class_id} is outside names")
        if not all(0 <= value <= 1 for value in (x, y, width, height)):
            errors.append(f"line {line_number}: coordinates must be normalized to 0-1")
        if width <= 0 or height <= 0:
            errors.append(f"line {line_number}: width and height must be positive")
        if x - width / 2 < 0 or x + width / 2 > 1 or y - height / 2 < 0 or y + height / 2 > 1:
            errors.append(f"line {line_number}: bounding box exceeds image boundaries")
    return errors


def validate_yolo_tree(root: Path) -> dict:
    yaml_candidates = [
        path for path in list(root.rglob("*.yaml")) + list(root.rglob("*.yml"))
        if path.name.lower() in ("data.yaml", "data.yml")
    ]
    all_records = []
    valid_images = 0
    checked_sources = []
    for data_yaml in yaml_candidates:
        source_root = data_yaml.parent
        names = load_names(data_yaml)
        checked_sources.append(str(source_root))
        for image in iter_images(source_root):
            annotation = image.with_suffix(".txt")
            if not annotation.exists():
                annotation = source_root / "labels" / image.relative_to(source_root).with_suffix(".txt")
            if not annotation.exists():
                annotation = image.parent.parent / "labels" / f"{image.stem}.txt"
            errors = validate_annotation_file(annotation, names)
            if errors:
                all_records.append({"image": str(image), "annotation": str(annotation), "errors": errors})
            else:
                valid_images += 1
    return {"root": str(root), "invalid_images": len(all_records), "valid_images": valid_images,
            "records": all_records, "checked_sources": checked_sources,
            "class_names": None}


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate YOLO labels")
    parser.add_argument("--directory", type=Path, default=DATASETS_ROOT)
    args = parser.parse_args()
    ensure_layout()
    report = validate_yolo_tree(args.directory)
    write_json(DATASETS_ROOT / "metadata" / "yolo_validation.json", report)
    print(f"Validated {report['valid_images'] + report['invalid_images']} images")


if __name__ == "__main__":
    main()
